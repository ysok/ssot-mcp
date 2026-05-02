from __future__ import annotations

from dataclasses import dataclass

from ssot_mcp.paths import collection_name, slug
from ssot_mcp.services.git_providers import normalize_provider
from ssot_mcp.services.chroma_store import chromadb_call_with_retry, get_chroma_client
from ssot_mcp.services.embed_model import get_sentence_transformer, sentence_transformer_encode


@dataclass
class SearchHit:
    org: str
    repo: str
    file: str
    score: float
    snippet: str


def semantic_repo_search(
    org: str, repo: str, query: str, top_k: int = 10, *, git_provider: str = "github"
) -> list[SearchHit]:
    return _search_collections(
        [collection_name(org, repo, git_provider=git_provider)], org, query, top_k
    )


def semantic_org_search(org: str, query: str, top_k: int = 10, *, git_provider: str = "github") -> list[SearchHit]:
    p = normalize_provider(git_provider)
    if p == "github":
        prefix = f"{slug(org)}_"
    else:
        prefix = f"{slug(p)}_{slug(org)}_"
    client = get_chroma_client()
    names = chromadb_call_with_retry(
        lambda: [c.name for c in client.list_collections() if c.name.startswith(prefix)],
        what="Chroma list_collections",
    )
    if not names:
        return []
    return _search_collections(names, org, query, top_k)


def _search_collections(names: list[str], default_org: str, query: str, top_k: int) -> list[SearchHit]:
    model = get_sentence_transformer()
    qemb = sentence_transformer_encode(model, [query], show_progress_bar=False)[0].tolist()
    client = get_chroma_client()
    hits: list[SearchHit] = []
    per = max(1, top_k // max(1, len(names)))
    for name in names:
        try:
            coll = chromadb_call_with_retry(
                lambda n=name: client.get_collection(name=n),
                what=f"Chroma get_collection {name}",
            )
        except Exception:
            continue
        res = chromadb_call_with_retry(
            lambda: coll.query(query_embeddings=[qemb], n_results=per),
            what=f"Chroma query {name}",
        )
        ids = res.get("ids") or [[]]
        docs = res.get("documents") or [[]]
        metas = res.get("metadatas") or [[]]
        dists = res.get("distances") or [[]]
        if not ids or not ids[0]:
            continue
        for i, _doc_id in enumerate(ids[0]):
            doc = docs[0][i] if docs and docs[0] else ""
            meta = metas[0][i] if metas and metas[0] else {}
            dist = dists[0][i] if dists and dists[0] else 0.0
            score = 1.0 / (1.0 + float(dist))
            hits.append(
                SearchHit(
                    org=str(meta.get("org", default_org)),
                    repo=str(meta.get("repo", "")),
                    file=str(meta.get("file", "")),
                    score=round(score, 4),
                    snippet=(doc or "")[:2000],
                )
            )
    hits.sort(key=lambda h: h.score, reverse=True)
    return hits[:top_k]

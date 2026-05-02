from __future__ import annotations

from ssot_mcp.paths import index_org_root
from ssot_mcp.search.semantic import SearchHit
from ssot_mcp.services.zoekt_search import lexical_search


def lexical_repo_search(
    org: str, repo: str, query: str, top_k: int = 20, *, git_provider: str = "github"
) -> list[SearchHit]:
    hits = lexical_search(org, repo, query, limit=top_k, git_provider=git_provider)
    return [
        SearchHit(
            org=org,
            repo=repo,
            file=h.file,
            score=1.0,
            snippet=h.snippet,
        )
        for h in hits
    ]


def lexical_org_search(org: str, query: str, top_k: int = 20, *, git_provider: str = "github") -> list[SearchHit]:
    """Search each repository that has a Zoekt shard under this org (best-effort)."""
    root = index_org_root(org, git_provider=git_provider)
    if not root.is_dir():
        return []
    out: list[SearchHit] = []
    for child in sorted(root.iterdir()):
        if not child.is_dir():
            continue
        repo = child.name
        out.extend(
            lexical_repo_search(org, repo, query, top_k=max(5, top_k // 4), git_provider=git_provider)
        )
    out.sort(key=lambda h: len(h.snippet), reverse=True)
    return out[:top_k]

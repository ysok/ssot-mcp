from __future__ import annotations

import logging
import shutil

from ssot_mcp.paths import collection_name, cross_deps_dir, index_dir, repo_source_dir, semantic_dir
from ssot_mcp.services.git_providers import normalize_provider
from ssot_mcp.services.chroma_store import chromadb_call_with_retry, get_chroma_client

_logger = logging.getLogger(__name__)


def delete_repository_data(org: str, repo: str, *, git_provider: str = "github") -> None:
    gp = normalize_provider(git_provider)
    for path in (
        repo_source_dir(org, repo, git_provider=gp),
        semantic_dir(org, repo, git_provider=gp),
        index_dir(org, repo, git_provider=gp),
        cross_deps_dir(org, repo, git_provider=gp),
    ):
        if path.is_dir():
            shutil.rmtree(path, ignore_errors=True)
    try:
        nm = collection_name(org, repo, git_provider=gp)
        chromadb_call_with_retry(
            lambda: get_chroma_client().delete_collection(nm),
            what=f"Chroma delete_collection {nm}",
        )
    except Exception as exc:
        _logger.debug("Chroma delete_collection failed (collection may not exist): %s", exc)

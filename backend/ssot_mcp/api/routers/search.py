from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from ssot_mcp.api.deps import require_org_scope
from ssot_mcp.api.schemas import SearchBody
from ssot_mcp.search.lexical import lexical_org_search, lexical_repo_search
from ssot_mcp.search.semantic import semantic_org_search, semantic_repo_search

router = APIRouter(tags=["search"])


@router.post("/search")
def search(body: SearchBody) -> list[dict[str, Any]]:
    org = require_org_scope(body.org, git_provider=body.git_provider)
    q = (body.query or "").strip()
    if not q:
        raise HTTPException(400, "query required")
    if body.scope == "repo":
        if not body.repo:
            raise HTTPException(400, "repo required for scope=repo")
        if body.mode == "semantic":
            hits = semantic_repo_search(org, body.repo.strip(), q, git_provider=body.git_provider)
        else:
            hits = lexical_repo_search(org, body.repo.strip(), q, git_provider=body.git_provider)
    else:
        if body.mode == "semantic":
            hits = semantic_org_search(org, q, git_provider=body.git_provider)
        else:
            hits = lexical_org_search(org, q, git_provider=body.git_provider)
    return [
        {
            "org": h.org,
            "repo": h.repo,
            "file": h.file,
            "score": h.score,
            "snippet": h.snippet,
        }
        for h in hits
    ]

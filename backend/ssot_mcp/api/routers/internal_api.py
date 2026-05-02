from __future__ import annotations

import json
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query

from ssot_mcp.api.deps import require_org_scope, require_repo_name
from ssot_mcp.paths import chunk_manifest_path, cross_deps_dir

router = APIRouter(tags=["internal"])


@router.get("/internal/chunks")
def internal_chunks(
    org: Annotated[str, Query(...)],
    repo: Annotated[str, Query(...)],
    path: Annotated[str, Query(..., description="relative path")],
    git_provider: Annotated[str, Query()] = "github",
) -> dict[str, Any]:
    """Fetch chunk lines for a file from the semantic manifest (MCP / tools)."""
    org = require_org_scope(org, git_provider=git_provider)
    repo = require_repo_name(repo)
    p = chunk_manifest_path(org, repo, git_provider=git_provider)
    if not p.is_file():
        raise HTTPException(404, "chunks not found")
    matches: list[dict[str, Any]] = []
    with p.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            if row.get("relative_path") == path:
                matches.append(row)
    return {"org": org, "repo": repo, "path": path, "chunks": matches}


@router.get("/internal/dependencies")
def internal_dependencies(
    org: Annotated[str, Query(...)],
    repo: Annotated[str, Query(...)],
    git_provider: Annotated[str, Query()] = "github",
) -> dict[str, Any]:
    from ssot_mcp.services.dependencies import scan_dependencies

    org = require_org_scope(org, git_provider=git_provider)
    repo = require_repo_name(repo)
    return scan_dependencies(org, repo, git_provider=git_provider)


@router.get("/internal/cross-deps")
def internal_cross_deps(
    org: Annotated[str, Query(...)],
    repo: Annotated[str, Query(...)],
    git_provider: Annotated[str, Query()] = "github",
) -> dict[str, Any]:
    """Edges from `repo` to other repos under `org` (written by `task_cross_deps`)."""
    org = require_org_scope(org, git_provider=git_provider)
    repo = require_repo_name(repo)
    try:
        p = cross_deps_dir(org, repo, git_provider=git_provider) / "edges.json"
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    if not p.is_file():
        raise HTTPException(404, "cross-deps edges not found (workflow must finish the cross_deps step)")
    return json.loads(p.read_text(encoding="utf-8"))

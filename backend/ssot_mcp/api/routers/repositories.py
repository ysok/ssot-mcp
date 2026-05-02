from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query

from ssot_mcp.api.common import repository_row_dict
from ssot_mcp.api.deps import SessionDep, require_org_scope, require_repo_name
from ssot_mcp.api.schemas import PatchRepoBody, StatusBatchBody
from ssot_mcp.services import repository_state
from ssot_mcp.services.prefect_trigger import cancel_repository_flow_run, get_trigger
from ssot_mcp.services.repo_cleanup import delete_repository_data

router = APIRouter(tags=["repositories"])


@router.get("/organizations")
def list_organizations(db: SessionDep) -> dict[str, Any]:
    orgs = repository_state.list_orgs(db)
    return {"organizations": orgs}


@router.get("/repositories")
def list_repositories(
    db: SessionDep,
    org: Annotated[str | None, Query()] = None,
    git_provider: Annotated[str, Query()] = "github",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 50,
    q: Annotated[str | None, Query(description="Filter by org, repo name, slug, or GitHub URL substring")] = None,
) -> dict[str, Any]:
    if org is None or not str(org).strip():
        page_rows, total = repository_state.list_all_page(db, page, page_size, search=q)
        return {
            "items": [repository_row_dict(r) for r in page_rows],
            "total": total,
            "page": page,
            "page_size": page_size,
        }
    org_n = require_org_scope(org, git_provider=git_provider)
    page_rows, total = repository_state.list_org_page(db, org_n, page, page_size, search=q)
    return {
        "items": [repository_row_dict(r) for r in page_rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.post("/repositories/status-batch")
def status_batch(body: StatusBatchBody, db: SessionDep) -> dict[str, Any]:
    org = require_org_scope(body.org, git_provider=body.git_provider)
    items: list[dict[str, Any]] = []
    for name in body.repos:
        name = name.strip()
        if not name:
            continue
        row = repository_state.get_by_org_repo(db, org, name)
        if row is None:
            items.append({"org": org, "name": name, "missing": True})
        else:
            items.append(repository_row_dict(row))
    return {"org": org, "items": items}


@router.get("/repositories/{repo}")
def repository_detail(
    repo: str,
    db: SessionDep,
    org: Annotated[str, Query(...)],
    git_provider: Annotated[str, Query()] = "github",
) -> dict[str, Any]:
    org = require_org_scope(org, git_provider=git_provider)
    row = repository_state.get_by_org_repo(db, org, repo.strip())
    if row is None:
        raise HTTPException(404, "not found")
    return repository_row_dict(row)


@router.post("/repositories/{repo}/retry")
async def retry_repository(
    repo: str,
    db: SessionDep,
    org: Annotated[str, Query(...)],
    git_provider: Annotated[str, Query()] = "github",
) -> dict[str, Any]:
    org = require_org_scope(org, git_provider=git_provider)
    updated = repository_state.reset_for_retry(db, org, repo.strip())
    if updated is None:
        raise HTTPException(404, "not found")
    run_id = await get_trigger().trigger_process_repository(org, repo.strip())
    repository_state.set_flow_run_id(db, org, repo.strip(), run_id)
    return {"org": org, "repo": repo.strip(), "flow_run_id": run_id, "status": "pending"}


@router.patch("/repositories/{repo}")
def patch_repository(
    repo: str,
    db: SessionDep,
    body: PatchRepoBody,
    org: Annotated[str, Query(...)],
    git_provider: Annotated[str, Query()] = "github",
) -> dict[str, Any]:
    org = require_org_scope(org, git_provider=git_provider)
    fs = body.model_fields_set
    if not fs.intersection({"source_org", "source_repo"}):
        raise HTTPException(400, "no fields")
    row = repository_state.patch_sources(
        db,
        org,
        repo.strip(),
        source_org=body.source_org if "source_org" in fs else None,
        source_repo=body.source_repo if "source_repo" in fs else None,
        only_source_org="source_org" in fs,
        only_source_repo="source_repo" in fs,
    )
    if row is None:
        raise HTTPException(404, "not found")
    return repository_row_dict(row)


@router.delete("/repositories/{repo}")
async def delete_repository(
    repo: str,
    db: SessionDep,
    org: Annotated[str, Query(...)],
    git_provider: Annotated[str, Query()] = "github",
) -> dict[str, Any]:
    org = require_org_scope(org, git_provider=git_provider)
    name = repo.strip()
    row = repository_state.get_by_org_repo(db, org, name)
    if row is None:
        raise HTTPException(404, "not found")
    await cancel_repository_flow_run(row.flow_run_id)
    gp = getattr(row, "git_provider", None) or git_provider
    delete_repository_data(org, name, git_provider=gp)
    repository_state.delete_row(db, org, name)
    return {"org": org, "repo": name, "deleted": True}

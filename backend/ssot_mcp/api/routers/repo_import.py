from __future__ import annotations

from typing import Any

import httpx
from fastapi import APIRouter, HTTPException
from sqlalchemy.orm import Session

from ssot_mcp.api.deps import SessionDep, require_org_scope, require_repo_name
from ssot_mcp.api.schemas import (
    ImportLocalReposBody,
    ImportOrgBody,
    ImportOrgParseBody,
    ImportRepoBody,
    ImportRepoUrlBody,
)
from ssot_mcp.config import get_settings
from ssot_mcp.services import repository_state
from ssot_mcp.services.git_provider_registry import (
    assert_registered_git_provider,
    git_provider_supports_url_import,
    list_git_providers as list_git_providers_rows,
)
from ssot_mcp.services.git_providers import normalize_provider
from ssot_mcp.services.bitbucket_client import (
    fetch_bitbucket_repo,
    list_workspace_repo_slugs,
    verify_bitbucket_workspace,
)
from ssot_mcp.services.gitea_client import (
    fetch_gitea_repo,
    gitea_hostname,
    list_org_or_user_repo_names,
    verify_gitea_org_or_user,
)
from ssot_mcp.services.github_org import fetch_github_repo, list_org_repos
from ssot_mcp.services.gitlab_client import (
    fetch_gitlab_project,
    gitlab_hostname,
    list_group_project_names,
    verify_gitlab_group_exists,
)
from ssot_mcp.services.local_sources_scan import assert_git_repo_on_disk, scan_local_sources
from ssot_mcp.services.prefect_trigger import get_trigger
from ssot_mcp.services.repo_urls import (
    ParsedRepoRef,
    normalize_import_org_input,
    parse_remote_repo_ref,
)

router = APIRouter(tags=["import"])


def _force_provider_for_url_import(db: Session, raw: str | None) -> str | None:
    """Optional explicit provider for URL parsing; slug must exist in ``git_providers`` with URL import enabled."""
    if raw is None or not str(raw).strip():
        return None
    try:
        slug = assert_registered_git_provider(db, str(raw).strip())
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    if not git_provider_supports_url_import(db, slug):
        raise HTTPException(
            status_code=400,
            detail=f"URL-based import is not enabled for git_provider {slug!r} in the server catalog.",
        )
    return slug


def _resolve_import_org(
    db: Session, org: str, git_provider: str | None
) -> tuple[Any, str, str]:
    """Parse org input; returns ``(settings, provider_slug, org_key)`` or raises HTTPException."""
    settings = get_settings()
    forced = _force_provider_for_url_import(db, git_provider)
    try:
        provider, org_key = normalize_import_org_input(
            org,
            gitlab_api_host=gitlab_hostname(settings.gitlab_base_url),
            gitea_api_host=gitea_hostname(settings.gitea_base_url),
            force_git_provider=forced,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return settings, provider, org_key


def _parse_repo_url(db: Session, url: str, git_provider: str | None) -> ParsedRepoRef:
    settings = get_settings()
    forced = _force_provider_for_url_import(db, git_provider)
    try:
        return parse_remote_repo_ref(
            url,
            gitlab_api_host=gitlab_hostname(settings.gitlab_base_url),
            gitea_api_host=gitea_hostname(settings.gitea_base_url),
            force_git_provider=forced,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@router.get("/git-providers")
def get_git_providers(db: SessionDep) -> dict[str, Any]:
    return {"providers": list_git_providers_rows(db)}


@router.post("/import-org/parse")
def import_org_parse(body: ImportOrgParseBody, db: SessionDep) -> dict[str, str]:
    _, provider, org_key = _resolve_import_org(db, body.org, body.git_provider)
    return {"org": org_key, "git_provider": provider}


@router.post("/import-org")
async def import_org(body: ImportOrgBody, db: SessionDep) -> dict[str, Any]:
    settings, provider, org_key = _resolve_import_org(db, body.org, body.git_provider)
    trigger = get_trigger()
    flow_runs: list[dict[str, str]] = []
    if provider == "github":
        repos = await _github_org_repos(org_key, settings)
    elif provider == "gitlab":
        if not await verify_gitlab_group_exists(
            org_key,
            token=settings.gitlab_token or None,
            gitlab_base_url=settings.gitlab_base_url,
        ):
            raise HTTPException(
                404,
                "GitLab group not found. Check the namespace path and GITLAB_TOKEN, or import a single repository from its URL.",
            )
        repos = await list_group_project_names(
            org_key,
            token=settings.gitlab_token or None,
            gitlab_base_url=settings.gitlab_base_url,
        )
    elif provider == "bitbucket":
        if not await verify_bitbucket_workspace(
            org_key,
            username=settings.bitbucket_username or None,
            password=settings.bitbucket_token or None,
        ):
            raise HTTPException(
                404,
                "Bitbucket workspace not found, or BITBUCKET_USERNAME / BITBUCKET_TOKEN are not configured.",
            )
        try:
            repos = await list_workspace_repo_slugs(
                org_key,
                username=settings.bitbucket_username or None,
                password=settings.bitbucket_token or None,
            )
        except ValueError as e:
            raise HTTPException(400, str(e)) from e
    elif provider == "gitea":
        if not await verify_gitea_org_or_user(
            org_key,
            token=settings.gitea_token or None,
            gitea_base_url=settings.gitea_base_url,
        ):
            raise HTTPException(
                404,
                "Gitea organization or user not found. Check the path, GITEA_BASE_URL, and GITEA_TOKEN if the resource is private.",
            )
        repos = await list_org_or_user_repo_names(
            org_key,
            token=settings.gitea_token or None,
            gitea_base_url=settings.gitea_base_url,
        )
    else:
        raise HTTPException(400, f"Unsupported git_provider for import-org: {provider}")
    for name in repos:
        repository_state.upsert_pending(db, org_key, name, git_provider=provider)
        run_id = await trigger.trigger_process_repository(org_key, name)
        repository_state.set_flow_run_id(db, org_key, name, run_id)
        flow_runs.append({"repo": name, "flow_run_id": run_id})
    return {"org": org_key, "git_provider": provider, "count": len(repos), "triggered": flow_runs}


async def _github_org_repos(org: str, settings: Any) -> list[str]:
    try:
        return await list_org_repos(org, token=settings.github_token or None)
    except httpx.HTTPStatusError as e:
        detail = (e.response.text or str(e))[:2000]
        raise HTTPException(e.response.status_code, detail=detail) from e


async def import_repository_core(
    db: Session,
    org: str,
    repo: str,
    *,
    git_provider: str = "github",
) -> dict[str, Any]:
    gp = normalize_provider(git_provider)
    org_n = require_org_scope(org, git_provider=gp)
    repo_n = require_repo_name(repo)
    settings = get_settings()
    if gp == "github":
        raw = await fetch_github_repo(org_n, repo_n, token=settings.github_token or None)
    elif gp == "gitlab":
        path_ns = f"{org_n}/{repo_n}"
        raw = await fetch_gitlab_project(
            path_ns,
            token=settings.gitlab_token or None,
            gitlab_base_url=settings.gitlab_base_url,
        )
    elif gp == "bitbucket":
        raw = await fetch_bitbucket_repo(
            org_n,
            repo_n,
            username=settings.bitbucket_username or None,
            password=settings.bitbucket_token or None,
        )
    elif gp == "gitea":
        raw = await fetch_gitea_repo(
            org_n,
            repo_n,
            token=settings.gitea_token or None,
            gitea_base_url=settings.gitea_base_url,
        )
    else:
        raise HTTPException(400, f"import-repo metadata lookup is not implemented for git_provider {gp!r}")
    if raw is None:
        raise HTTPException(404, "repository not found")
    if gp in ("github", "gitlab", "gitea") and raw.get("archived"):
        raise HTTPException(400, "repository is archived")
    repository_state.upsert_pending(db, org_n, repo_n, git_provider=gp)
    run_id = await get_trigger().trigger_process_repository(org_n, repo_n)
    repository_state.set_flow_run_id(db, org_n, repo_n, run_id)
    return {"org": org_n, "repo": repo_n, "git_provider": gp, "flow_run_id": run_id, "status": "pending"}


@router.post("/import-repo")
async def import_repo(body: ImportRepoBody, db: SessionDep) -> dict[str, Any]:
    return await import_repository_core(db, body.org, body.repo, git_provider=body.git_provider)


@router.post("/import-repo/parse")
def import_repo_parse(body: ImportRepoUrlBody, db: SessionDep) -> dict[str, str]:
    ref = _parse_repo_url(db, body.url, body.git_provider)
    return {"org": ref.org, "repo": ref.repo, "git_provider": ref.git_provider}


@router.post("/import-repo-from-url")
async def import_repo_from_url(body: ImportRepoUrlBody, db: SessionDep) -> dict[str, Any]:
    ref = _parse_repo_url(db, body.url, body.git_provider)
    return await import_repository_core(db, ref.org, ref.repo, git_provider=ref.git_provider)


@router.post("/scan/local-sources")
def post_scan_local_sources(db: SessionDep) -> dict[str, Any]:
    """List git working trees under ``DATA_ROOT/sources/{github|gitlab}/`` vs app DB registration."""
    return scan_local_sources(db)


@router.post("/import/local-repos")
async def import_local_repos(body: ImportLocalReposBody, db: SessionDep) -> dict[str, Any]:
    """Register repos already on disk and trigger the processing flow (no remote API lookup)."""
    trigger = get_trigger()
    imported: list[dict[str, str]] = []
    errors: list[dict[str, str]] = []
    for item in body.repos:
        gp = normalize_provider(item.git_provider)
        try:
            org_n = require_org_scope(item.org, git_provider=gp)
            repo_n = require_repo_name(item.repo)
            assert_git_repo_on_disk(org_n, repo_n, gp)
        except ValueError as e:
            errors.append({"org": item.org, "repo": item.repo, "detail": str(e)})
            continue
        except HTTPException as e:
            detail = e.detail if isinstance(e.detail, str) else str(e.detail)
            errors.append({"org": item.org, "repo": item.repo, "detail": detail})
            continue
        repository_state.upsert_pending(db, org_n, repo_n, git_provider=gp)
        run_id = await trigger.trigger_process_repository(org_n, repo_n)
        repository_state.set_flow_run_id(db, org_n, repo_n, run_id)
        imported.append(
            {"org": org_n, "repo": repo_n, "git_provider": gp, "flow_run_id": run_id},
        )
    return {"imported": imported, "errors": errors, "imported_count": len(imported), "error_count": len(errors)}

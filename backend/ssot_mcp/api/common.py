"""Shared serialization and Prefect UI URL helpers."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from ssot_mcp.config import get_settings
from ssot_mcp.models.repository import Repository
from ssot_mcp.services.git_providers import normalize_provider
from ssot_mcp.services.gitlab_client import gitlab_hostname
from ssot_mcp.services.gitea_client import gitea_hostname
from ssot_mcp.services.repo_urls import web_repo_url


def iso_utc_z(dt: datetime | None) -> str:
    if dt is None:
        return ""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return dt.isoformat().replace("+00:00", "Z")


def prefect_ui_base_url() -> str:
    s = get_settings()
    explicit = (s.prefect_ui_url or "").strip().rstrip("/")
    if explicit:
        return explicit
    p = (s.prefect_api_url or "").strip().rstrip("/")
    if p.endswith("/api"):
        return p[:-4]
    return p


def prefect_flow_run_url(flow_run_id: str | None) -> str:
    fid = (flow_run_id or "").strip()
    if not fid:
        return ""
    base = prefect_ui_base_url()
    if not base:
        return ""
    return f"{base}/flow-runs/flow-run/{fid}"


def repository_row_dict(r: Repository) -> dict[str, Any]:
    err = None
    if r.error_message:
        err = {"code": r.error_code, "message": r.error_message, "detail": r.error_detail}
    fid = (r.flow_run_id or "").strip()
    s = get_settings()
    gp = normalize_provider(getattr(r, "git_provider", None) or "github")
    web_host: str | None = None
    if gp == "gitlab":
        web_host = gitlab_hostname(s.gitlab_base_url)
    elif gp == "gitea":
        web_host = gitea_hostname(s.gitea_base_url)
    web_url = web_repo_url(git_provider=gp, org=r.org, repo=r.name, host=web_host)
    return {
        "org": r.org,
        "name": r.name,
        "repository": r.name,
        "git_provider": gp,
        "web_url": web_url,
        "status": r.status.value,
        "current_step": r.current_step.value,
        "last_successful_step": r.last_successful_step,
        "created_at": iso_utc_z(r.created_at),
        "queued_at": iso_utc_z(r.queued_at),
        "updated_at": iso_utc_z(r.updated_at),
        "workflow_started_at": iso_utc_z(r.workflow_started_at),
        "flow_run_id": fid,
        "prefect_flow_run_url": prefect_flow_run_url(r.flow_run_id),
        "error": err,
    }

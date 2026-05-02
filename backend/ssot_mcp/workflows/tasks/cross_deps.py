"""Prefect task: materialize cross-repository dependency edges."""

from __future__ import annotations

import time

from prefect import get_run_logger, task

from ssot_mcp.config import get_settings
from ssot_mcp.models.db import SessionLocal
from ssot_mcp.models.repository import WorkflowStep
from ssot_mcp.paths import cross_deps_dir, repo_source_dir
from ssot_mcp.services import repository_state
from ssot_mcp.services.cross_deps import materialize_cross_deps
from ssot_mcp.services.git_utils import git_head
from ssot_mcp.services.workflow_resume import step_completed_through


@task(name="task_cross_deps", retries=1, retry_delay_seconds=15)
def task_cross_deps(org: str, repo: str) -> str:
    """Resolve first-party references to sibling repos (manifests); write edges.json + head marker."""
    log = get_run_logger()
    db = SessionLocal()
    try:
        row = repository_state.get_by_org_repo(db, org, repo)
        gp = (getattr(row, "git_provider", None) or "github") if row else "github"
        checkout = repo_source_dir(org, repo, git_provider=gp)
        head = git_head(checkout) or ""
        out_dir = cross_deps_dir(org, repo, git_provider=gp)
        marker = out_dir / "cross_deps_head.txt"
        edges_file = out_dir / "edges.json"
        last = row.last_successful_step if row else None
        if (
            step_completed_through(last, WorkflowStep.cross_deps)
            and edges_file.is_file()
            and marker.is_file()
            and head
            and marker.read_text(encoding="utf-8").strip() == head.strip()
        ):
            log.info(f"skip cross_deps (edges present, head unchanged) {org}/{repo}")
            return str(edges_file)
        repository_state.mark_running(db, org, repo, WorkflowStep.cross_deps)
    finally:
        db.close()
    head_disp = (head[:12] + "…") if len(head) > 12 else head or "?"
    log.info(f"cross_deps: scanning manifests for {org}/{repo} head={head_disp}")
    t0 = time.perf_counter()
    s = get_settings()
    path = materialize_cross_deps(
        org, repo, git_head=head, git_provider=gp, gitlab_base_url=s.gitlab_base_url
    )
    log.info(f"cross_deps: finished {org}/{repo} in {time.perf_counter() - t0:.1f}s → {path}")
    db = SessionLocal()
    try:
        repository_state.mark_step_success(db, org, repo, WorkflowStep.cross_deps)
    finally:
        db.close()
    return str(path)

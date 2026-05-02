"""Prefect task: git clone / pull."""

from __future__ import annotations

import time

from prefect import get_run_logger, task

from ssot_mcp.config import get_settings
from ssot_mcp.models.db import SessionLocal
from ssot_mcp.models.repository import WorkflowStep
from ssot_mcp.paths import repo_source_dir
from ssot_mcp.services import repository_state
from ssot_mcp.services.clone_service import clone_or_pull
from ssot_mcp.services.workflow_resume import step_completed_through


@task(name="task_clone", retries=2, retry_delay_seconds=30)
def task_clone(org: str, repo: str) -> str:
    log = get_run_logger()
    db = SessionLocal()
    try:
        row = repository_state.get_by_org_repo(db, org, repo)
        if row is None:
            raise ValueError(f"repository not in database: {org}/{repo} (queue an import first)")
        last = row.last_successful_step
        so, sr = row.source_org, row.source_repo
        gp = getattr(row, "git_provider", None) or "github"
        checkout = repo_source_dir(org, repo, git_provider=gp)
        if step_completed_through(last, WorkflowStep.clone) and (checkout / ".git").is_dir():
            log.info(f"skip clone (already done) {org}/{repo}")
            return str(checkout)
        repository_state.mark_running(db, org, repo, WorkflowStep.clone)
    finally:
        db.close()
    if so or sr:
        log.info(f"clone: starting {org}/{repo} (fork source {so or org}/{sr or repo}) → {checkout}")
    else:
        log.info(f"clone: starting {org}/{repo} → {checkout}")
    t0 = time.perf_counter()
    s = get_settings()
    path = clone_or_pull(
        org,
        repo,
        git_provider=gp,
        gitlab_base_url=s.gitlab_base_url,
        source_org=so,
        source_repo=sr,
    )
    log.info(f"clone: finished {org}/{repo} in {time.perf_counter() - t0:.1f}s → {path}")
    db = SessionLocal()
    try:
        repository_state.mark_step_success(db, org, repo, WorkflowStep.clone)
    finally:
        db.close()
    return path

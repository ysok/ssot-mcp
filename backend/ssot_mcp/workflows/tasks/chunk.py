"""Prefect task: walk repository and write chunk manifest."""

from __future__ import annotations

import time

from prefect import get_run_logger, task

from ssot_mcp.models.db import SessionLocal
from ssot_mcp.models.repository import WorkflowStep
from ssot_mcp.paths import chunk_manifest_path
from ssot_mcp.services import repository_state
from ssot_mcp.services.chunker import write_chunks
from ssot_mcp.services.workflow_resume import step_completed_through


@task(name="task_chunk", retries=1, retry_delay_seconds=15)
def task_chunk(org: str, repo: str) -> str:
    log = get_run_logger()
    db = SessionLocal()
    try:
        row = repository_state.get_by_org_repo(db, org, repo)
        last = row.last_successful_step if row else None
        gp = (getattr(row, "git_provider", None) or "github") if row else "github"
        manifest = chunk_manifest_path(org, repo, git_provider=gp)
        if step_completed_through(last, WorkflowStep.chunk) and manifest.is_file():
            log.info(f"skip chunk (manifest present) {org}/{repo}")
            return str(manifest)
        repository_state.mark_running(db, org, repo, WorkflowStep.chunk)
    finally:
        db.close()
    log.info(f"chunk: writing manifest for {org}/{repo} (walk + split; may take minutes on large trees)")
    t0 = time.perf_counter()
    out = write_chunks(org, repo, git_provider=gp)
    log.info(f"chunk: finished {org}/{repo} in {time.perf_counter() - t0:.1f}s → {out}")
    db = SessionLocal()
    try:
        repository_state.mark_step_success(db, org, repo, WorkflowStep.chunk)
    finally:
        db.close()
    return str(out)

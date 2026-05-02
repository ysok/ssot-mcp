"""Prefect task: build Zoekt index shard."""

from __future__ import annotations

import time

from prefect import get_run_logger, task

from ssot_mcp.models.db import SessionLocal
from ssot_mcp.models.repository import WorkflowStep
from ssot_mcp.paths import head_marker_path, index_dir, zoekt_shard_dir
from ssot_mcp.services import repository_state
from ssot_mcp.services.workflow_resume import step_completed_through
from ssot_mcp.services.zoekt_index import build_zoekt_index


def _zoekt_index_populated(org: str, repo: str, *, git_provider: str) -> bool:
    p = zoekt_shard_dir(org, repo, git_provider=git_provider)
    if not p.is_dir():
        return False
    try:
        return any(p.iterdir())
    except OSError:
        return False


@task(name="task_index", retries=1, retry_delay_seconds=30)
def task_index(org: str, repo: str) -> str:
    log = get_run_logger()
    db = SessionLocal()
    try:
        row = repository_state.get_by_org_repo(db, org, repo)
        gp = (getattr(row, "git_provider", None) or "github") if row else "github"
        head_file = head_marker_path(org, repo, git_provider=gp)
        last = row.last_successful_step if row else None
        idx_marker = index_dir(org, repo, git_provider=gp) / "zoekt_head.txt"
        cur = head_file.read_text(encoding="utf-8").strip() if head_file.is_file() else ""
        if (
            step_completed_through(last, WorkflowStep.index)
            and _zoekt_index_populated(org, repo, git_provider=gp)
            and idx_marker.is_file()
            and cur
            and idx_marker.read_text().strip() == cur
        ):
            log.info(f"skip zoekt index (shards present, head unchanged) {org}/{repo}")
            return str(zoekt_shard_dir(org, repo, git_provider=gp))
        repository_state.mark_running(db, org, repo, WorkflowStep.index)
    finally:
        db.close()
    log.info(
        f"index: building Zoekt shard for {org}/{repo} (zoekt-git-index; can take a long time on large repos)"
    )
    t0 = time.perf_counter()
    out = build_zoekt_index(org, repo, git_provider=gp)
    log.info(f"index: finished {org}/{repo} in {time.perf_counter() - t0:.1f}s → {out}")
    if head_file.is_file():
        idx_marker = index_dir(org, repo, git_provider=gp) / "zoekt_head.txt"
        idx_marker.write_text(head_file.read_text(encoding="utf-8").strip(), encoding="utf-8")
    db = SessionLocal()
    try:
        repository_state.mark_step_success(db, org, repo, WorkflowStep.index)
    finally:
        db.close()
    return str(out)

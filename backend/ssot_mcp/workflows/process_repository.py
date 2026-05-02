"""Prefect flow: clone → chunk → embed → index → cross_deps with resume and structured failures."""

from __future__ import annotations

import traceback
from typing import Any

from prefect import flow, get_run_logger

from ssot_mcp.config import get_settings
from ssot_mcp.models.db import SessionLocal
from ssot_mcp.models.repository import WorkflowStatus, WorkflowStep
from ssot_mcp.services import repository_state
from ssot_mcp.workflows.tasks import (
    task_chunk,
    task_clone,
    task_cross_deps,
    task_embed,
    task_index,
)

# Re-export tasks on this module so ``importlib.reload(ssot_mcp.workflows.process_repository)``
# and Prefect entrypoints that expect attributes here keep working.
__all__ = [
    "process_repository",
    "task_chunk",
    "task_clone",
    "task_cross_deps",
    "task_embed",
    "task_index",
    "_persist_flow_run_terminal_to_db",
]


def _structured_err(exc: BaseException) -> tuple[str, str, str]:
    code = type(exc).__name__
    msg = str(exc).strip() or code
    detail = traceback.format_exc()[-16000:]
    return code, msg[:8000], detail


def _persist_flow_run_terminal_to_db(flow: Any, flow_run: Any, state: Any) -> None:
    """Prefect on_failure / on_crashed: sync SQLite when the engine ends the run (timeout, crash) without user code."""
    params = getattr(flow_run, "parameters", None) or {}
    org = str(params.get("org", "")).strip()
    repo = str(params.get("repo", "")).strip()
    if not org or not repo:
        return
    parts: list[str] = []
    if state is not None:
        for attr in ("message", "type", "name"):
            v = getattr(state, attr, None)
            if v is not None and str(v).strip():
                parts.append(str(v).strip())
    msg = (" | ".join(parts))[:8000] if parts else "Prefect ended the flow run without completing the workflow"
    db = SessionLocal()
    try:
        row = repository_state.get_by_org_repo(db, org, repo)
        if row is None or row.status == WorkflowStatus.completed:
            return
        step = row.current_step
        repository_state.mark_failed(
            db,
            org,
            repo,
            step=step,
            code="FlowRunTerminal",
            message=msg,
            detail=None,
        )
    finally:
        db.close()


def _process_repository_flow_timeout() -> float | None:
    t = int(get_settings().ssot_mcp_flow_timeout_seconds)
    return float(t) if t > 0 else None


@flow(
    name="process_repository",
    log_prints=True,
    timeout_seconds=_process_repository_flow_timeout(),
    on_failure=[_persist_flow_run_terminal_to_db],
    on_crashed=[_persist_flow_run_terminal_to_db],
)
def process_repository(org: str, repo: str) -> None:
    log = get_run_logger()
    org, repo = org.strip(), repo.strip()
    try:
        # Ordered pipeline: each step depends on the previous (clone → tree on disk; chunk → manifest;
        # embed → Chroma for semantic search; index → Zoekt for lexical search; cross_deps → sibling edges).
        task_clone(org, repo)  # git clone/pull — materialize sources for everything below.
        task_chunk(org, repo)  # walk repo → bounded text chunks + manifest (feeds embed + citations).
        task_embed(org, repo)  # encode chunks → Chroma vectors (semantic / natural-language search).
        task_index(org, repo)  # zoekt-git-index → shards (fast exact / regex code search).
        task_cross_deps(org, repo)  # parse manifests → edges.json vs other org repos (dependency graph).
        db = SessionLocal()
        try:
            repository_state.mark_completed(db, org, repo)
        finally:
            db.close()
        log.info(f"completed {org}/{repo}")
    except Exception as exc:
        code, msg, detail = _structured_err(exc)
        db = SessionLocal()
        try:
            row = repository_state.get_by_org_repo(db, org, repo)
            step = row.current_step if row else WorkflowStep.clone
            repository_state.mark_failed(db, org, repo, step=step, code=code, message=msg, detail=detail)
        finally:
            db.close()
        log.exception(f"failed {org}/{repo}")
        raise

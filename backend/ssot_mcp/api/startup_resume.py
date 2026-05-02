from __future__ import annotations

import asyncio
import logging

from ssot_mcp.models.db import SessionLocal
from ssot_mcp.models.repository import WorkflowStatus
from ssot_mcp.services import repository_state
from ssot_mcp.services.prefect_trigger import StartupResumeAction, get_trigger, startup_resume_decision

_log = logging.getLogger(__name__)


async def run_startup_resume(*, delay_s: float = 3.0) -> None:
    await asyncio.sleep(delay_s)
    trigger = get_trigger()
    db = SessionLocal()
    try:
        rows = repository_state.list_incomplete(db)
    finally:
        db.close()
    for row in rows:
        try:
            decision = await startup_resume_decision(row.status, row.flow_run_id)
            if decision.action == StartupResumeAction.SKIP_IN_FLIGHT:
                continue
            if decision.action == StartupResumeAction.SYNC_COMPLETED:
                db2 = SessionLocal()
                try:
                    fresh = repository_state.get_by_org_repo(db2, row.org, row.name)
                    if fresh is not None and fresh.status != WorkflowStatus.completed:
                        repository_state.mark_completed(db2, row.org, row.name)
                        _log.info(
                            "startup resume: marked %s/%s completed (Prefect run already finished)",
                            row.org,
                            row.name,
                        )
                finally:
                    db2.close()
                continue
            if decision.action == StartupResumeAction.SYNC_FAILED:
                db2 = SessionLocal()
                try:
                    fresh = repository_state.get_by_org_repo(db2, row.org, row.name)
                    if fresh is not None and fresh.status not in (
                        WorkflowStatus.completed,
                        WorkflowStatus.failed,
                    ):
                        repository_state.mark_failed(
                            db2,
                            row.org,
                            row.name,
                            step=fresh.current_step,
                            code="PrefectTerminal",
                            message=decision.prefect_summary or "Prefect flow run ended before API could sync",
                            detail=None,
                        )
                        _log.info(
                            "startup resume: marked %s/%s failed from Prefect terminal state",
                            row.org,
                            row.name,
                        )
                finally:
                    db2.close()
                continue
            rid = await trigger.trigger_process_repository(row.org, row.name)
            db2 = SessionLocal()
            try:
                repository_state.set_flow_run_id(db2, row.org, row.name, rid)
            finally:
                db2.close()
        except Exception:
            continue

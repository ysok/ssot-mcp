"""Unit tests for ``run_startup_resume`` (extracted from API lifespan)."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from ssot_mcp.models.repository import WorkflowStatus, WorkflowStep
from ssot_mcp.services.prefect_trigger import StartupResumeAction, StartupResumeResult


@pytest.mark.asyncio
async def test_run_startup_resume_skip_in_flight(monkeypatch: pytest.MonkeyPatch) -> None:
    from ssot_mcp.api import startup_resume as mod

    row = SimpleNamespace(org="o", name="r", status=WorkflowStatus.running, flow_run_id="id")
    monkeypatch.setattr(mod.repository_state, "list_incomplete", lambda _db: [row])
    dec = AsyncMock(return_value=StartupResumeResult(StartupResumeAction.SKIP_IN_FLIGHT))
    monkeypatch.setattr(mod, "startup_resume_decision", dec)
    trigger = MagicMock()
    monkeypatch.setattr(mod, "get_trigger", lambda: trigger)
    with patch.object(mod, "SessionLocal", return_value=MagicMock()):
        await mod.run_startup_resume(delay_s=0)
    dec.assert_awaited()
    trigger.trigger_process_repository.assert_not_called()


@pytest.mark.asyncio
async def test_run_startup_resume_sync_completed_marks_when_needed(monkeypatch: pytest.MonkeyPatch) -> None:
    from ssot_mcp.api import startup_resume as mod

    row = SimpleNamespace(org="o", name="r", status=WorkflowStatus.running, flow_run_id="id")
    monkeypatch.setattr(mod.repository_state, "list_incomplete", lambda _db: [row])
    monkeypatch.setattr(
        mod,
        "startup_resume_decision",
        AsyncMock(return_value=StartupResumeResult(StartupResumeAction.SYNC_COMPLETED)),
    )
    fresh = SimpleNamespace(status=WorkflowStatus.running, current_step=WorkflowStep.clone)
    mark_completed = MagicMock()
    monkeypatch.setattr(mod.repository_state, "get_by_org_repo", lambda _db, o, n: fresh)
    monkeypatch.setattr(mod.repository_state, "mark_completed", mark_completed)
    trigger = MagicMock()
    monkeypatch.setattr(mod, "get_trigger", lambda: trigger)
    with patch.object(mod, "SessionLocal", return_value=MagicMock()):
        await mod.run_startup_resume(delay_s=0)
    mark_completed.assert_called_once()


@pytest.mark.asyncio
async def test_run_startup_resume_sync_completed_noop_when_already_completed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from ssot_mcp.api import startup_resume as mod

    row = SimpleNamespace(org="o", name="r", status=WorkflowStatus.running, flow_run_id="id")
    monkeypatch.setattr(mod.repository_state, "list_incomplete", lambda _db: [row])
    monkeypatch.setattr(
        mod,
        "startup_resume_decision",
        AsyncMock(return_value=StartupResumeResult(StartupResumeAction.SYNC_COMPLETED)),
    )
    fresh = SimpleNamespace(status=WorkflowStatus.completed, current_step=WorkflowStep.complete)
    mark_completed = MagicMock()
    monkeypatch.setattr(mod.repository_state, "get_by_org_repo", lambda _db, o, n: fresh)
    monkeypatch.setattr(mod.repository_state, "mark_completed", mark_completed)
    monkeypatch.setattr(mod, "get_trigger", lambda: MagicMock())
    with patch.object(mod, "SessionLocal", return_value=MagicMock()):
        await mod.run_startup_resume(delay_s=0)
    mark_completed.assert_not_called()


@pytest.mark.asyncio
async def test_run_startup_resume_sync_failed_marks_when_needed(monkeypatch: pytest.MonkeyPatch) -> None:
    from ssot_mcp.api import startup_resume as mod

    row = SimpleNamespace(org="o", name="r", status=WorkflowStatus.running, flow_run_id="id")
    monkeypatch.setattr(mod.repository_state, "list_incomplete", lambda _db: [row])
    monkeypatch.setattr(
        mod,
        "startup_resume_decision",
        AsyncMock(
            return_value=StartupResumeResult(
                StartupResumeAction.SYNC_FAILED,
                prefect_summary="boom",
            )
        ),
    )
    fresh = SimpleNamespace(status=WorkflowStatus.running, current_step=WorkflowStep.embed)
    mark_failed = MagicMock()
    monkeypatch.setattr(mod.repository_state, "get_by_org_repo", lambda _db, o, n: fresh)
    monkeypatch.setattr(mod.repository_state, "mark_failed", mark_failed)
    monkeypatch.setattr(mod, "get_trigger", lambda: MagicMock())
    with patch.object(mod, "SessionLocal", return_value=MagicMock()):
        await mod.run_startup_resume(delay_s=0)
    mark_failed.assert_called_once()


@pytest.mark.asyncio
async def test_run_startup_resume_trigger_new(monkeypatch: pytest.MonkeyPatch) -> None:
    from ssot_mcp.api import startup_resume as mod

    row = SimpleNamespace(org="o", name="r", status=WorkflowStatus.pending, flow_run_id=None)
    monkeypatch.setattr(mod.repository_state, "list_incomplete", lambda _db: [row])
    monkeypatch.setattr(
        mod,
        "startup_resume_decision",
        AsyncMock(return_value=StartupResumeResult(StartupResumeAction.TRIGGER_NEW)),
    )
    trigger = MagicMock()
    trigger.trigger_process_repository = AsyncMock(return_value="new-run-id")
    monkeypatch.setattr(mod, "get_trigger", lambda: trigger)
    set_flow = MagicMock()
    monkeypatch.setattr(mod.repository_state, "set_flow_run_id", set_flow)
    with patch.object(mod, "SessionLocal", return_value=MagicMock()):
        await mod.run_startup_resume(delay_s=0)
    set_flow.assert_called_once()
    trigger.trigger_process_repository.assert_awaited_once_with("o", "r")


@pytest.mark.asyncio
async def test_run_startup_resume_swallows_row_exception(monkeypatch: pytest.MonkeyPatch) -> None:
    from ssot_mcp.api import startup_resume as mod

    row = SimpleNamespace(org="o", name="r", status=WorkflowStatus.pending, flow_run_id=None)
    monkeypatch.setattr(mod.repository_state, "list_incomplete", lambda _db: [row])
    monkeypatch.setattr(mod, "startup_resume_decision", AsyncMock(side_effect=RuntimeError("x")))
    monkeypatch.setattr(mod, "get_trigger", lambda: MagicMock())
    with patch.object(mod, "SessionLocal", return_value=MagicMock()):
        await mod.run_startup_resume(delay_s=0)

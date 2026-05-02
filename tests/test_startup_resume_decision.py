"""Tests for API startup resume: avoid duplicate Prefect runs for the same repository."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from prefect.client.schemas.objects import StateType
from prefect.exceptions import ObjectNotFound

from ssot_mcp.models.repository import WorkflowStatus
from ssot_mcp.services.prefect_trigger import StartupResumeAction, startup_resume_decision


@pytest.fixture(autouse=True)
def _enable_prefect_client_for_resume(monkeypatch: pytest.MonkeyPatch) -> None:
    """conftest sets SSOT_MCP_NO_PREFECT=1; these tests mock the Prefect client instead."""
    monkeypatch.setenv("SSOT_MCP_NO_PREFECT", "0")


def _flow_run_mock(state_type: StateType, *, message: str | None = None) -> MagicMock:
    fr = MagicMock()
    st = MagicMock()
    st.type = state_type
    st.message = message
    fr.state = st
    return fr


class _FakeClientCM:
    def __init__(self, client: MagicMock) -> None:
        self._client = client

    async def __aenter__(self) -> MagicMock:
        return self._client

    async def __aexit__(self, *args: object) -> None:
        return None


@pytest.mark.asyncio
async def test_resume_triggers_when_no_flow_run_id() -> None:
    r = await startup_resume_decision(WorkflowStatus.running, None)
    assert r.action == StartupResumeAction.TRIGGER_NEW
    r2 = await startup_resume_decision(WorkflowStatus.pending, "")
    assert r2.action == StartupResumeAction.TRIGGER_NEW


@pytest.mark.asyncio
async def test_resume_triggers_on_invalid_uuid() -> None:
    r = await startup_resume_decision(WorkflowStatus.running, "not-a-uuid")
    assert r.action == StartupResumeAction.TRIGGER_NEW


@pytest.mark.asyncio
async def test_resume_skips_when_prefect_still_running() -> None:
    client = MagicMock()
    client.read_flow_run = AsyncMock(return_value=_flow_run_mock(StateType.RUNNING))
    with patch("prefect.client.orchestration.get_client", return_value=_FakeClientCM(client)):
        r = await startup_resume_decision(WorkflowStatus.running, "550e8400-e29b-41d4-a716-446655440000")
    assert r.action == StartupResumeAction.SKIP_IN_FLIGHT
    client.read_flow_run.assert_awaited_once()


@pytest.mark.asyncio
async def test_resume_triggers_when_prefect_run_missing() -> None:
    client = MagicMock()
    client.read_flow_run = AsyncMock(side_effect=ObjectNotFound("missing"))
    with patch("prefect.client.orchestration.get_client", return_value=_FakeClientCM(client)):
        r = await startup_resume_decision(WorkflowStatus.running, "550e8400-e29b-41d4-a716-446655440000")
    assert r.action == StartupResumeAction.TRIGGER_NEW


@pytest.mark.asyncio
async def test_resume_sync_completed_when_prefect_completed() -> None:
    client = MagicMock()
    client.read_flow_run = AsyncMock(return_value=_flow_run_mock(StateType.COMPLETED, message="All set"))
    with patch("prefect.client.orchestration.get_client", return_value=_FakeClientCM(client)):
        r = await startup_resume_decision(WorkflowStatus.running, "550e8400-e29b-41d4-a716-446655440000")
    assert r.action == StartupResumeAction.SYNC_COMPLETED
    assert r.prefect_summary == "All set"


@pytest.mark.asyncio
async def test_resume_sync_failed_when_prefect_failed() -> None:
    client = MagicMock()
    client.read_flow_run = AsyncMock(return_value=_flow_run_mock(StateType.FAILED, message="boom"))
    with patch("prefect.client.orchestration.get_client", return_value=_FakeClientCM(client)):
        r = await startup_resume_decision(WorkflowStatus.pending, "550e8400-e29b-41d4-a716-446655440000")
    assert r.action == StartupResumeAction.SYNC_FAILED
    assert "FAILED" in (r.prefect_summary or "")
    assert "boom" in (r.prefect_summary or "")

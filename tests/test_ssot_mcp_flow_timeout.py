from __future__ import annotations

from types import SimpleNamespace

import pytest


@pytest.fixture(autouse=True)
def clear_settings_cache():
    from ssot_mcp.config import get_settings

    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_ssot_mcp_flow_timeout_zero_disables(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SSOT_MCP_FLOW_TIMEOUT_SECONDS", "0")
    import importlib

    m = importlib.import_module("ssot_mcp.workflows.process_repository")
    importlib.reload(m)
    assert m.process_repository.timeout_seconds is None


def test_persist_hook_marks_failed_on_terminal(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'hook.db'}")
    monkeypatch.setenv("DATA_ROOT", str(tmp_path / "data"))
    monkeypatch.setenv("CHROMA_PATH", str(tmp_path / "chroma"))
    from ssot_mcp.models.db import SessionLocal, init_db
    from ssot_mcp.models.repository import WorkflowStatus
    from ssot_mcp.services import repository_state
    from ssot_mcp.workflows.process_repository import _persist_flow_run_terminal_to_db

    init_db()
    db = SessionLocal()
    try:
        repository_state.upsert_pending(db, "hook-org", "hook-repo")
    finally:
        db.close()

    state = SimpleNamespace(message="Flow run exceeded timeout of 10800 seconds", type="FAILED", name="Failed")
    flow_run = SimpleNamespace(parameters={"org": "hook-org", "repo": "hook-repo"})
    _persist_flow_run_terminal_to_db(None, flow_run, state)

    db2 = SessionLocal()
    try:
        row = repository_state.get_by_org_repo(db2, "hook-org", "hook-repo")
        assert row is not None
        assert row.status == WorkflowStatus.failed
        assert row.error_code == "FlowRunTerminal"
        assert "timeout" in (row.error_message or "").lower()
    finally:
        db2.close()

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from ssot_mcp.api import common
from ssot_mcp.models.repository import Repository, WorkflowStatus, WorkflowStep


def test_iso_utc_z_none() -> None:
    assert common.iso_utc_z(None) == ""


def test_iso_utc_z_naive() -> None:
    dt = datetime(2024, 1, 2, 3, 4, 5)
    s = common.iso_utc_z(dt)
    assert s.endswith("Z")
    assert "2024-01-02" in s


def test_iso_utc_z_aware() -> None:
    dt = datetime(2024, 1, 2, 3, 4, 5, tzinfo=timezone.utc)
    assert common.iso_utc_z(dt).endswith("Z")


def test_prefect_ui_base_url_explicit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PREFECT_UI_URL", "https://ui.example/prefect")
    from ssot_mcp.config import get_settings

    get_settings.cache_clear()
    assert common.prefect_ui_base_url() == "https://ui.example/prefect"


def test_prefect_ui_base_url_from_api_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PREFECT_UI_URL", raising=False)
    monkeypatch.setenv("PREFECT_API_URL", "http://localhost:4200/api")
    from ssot_mcp.config import get_settings

    get_settings.cache_clear()
    assert common.prefect_ui_base_url() == "http://localhost:4200"


def test_prefect_flow_run_url_empty() -> None:
    assert common.prefect_flow_run_url(None) == ""
    assert common.prefect_flow_run_url("") == ""


def test_repository_row_dict_minimal(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PREFECT_UI_URL", raising=False)
    monkeypatch.setenv("PREFECT_API_URL", "http://x/api")
    from ssot_mcp.config import get_settings

    get_settings.cache_clear()
    r = Repository(
        org="o",
        name="n",
        status=WorkflowStatus.pending,
        current_step=WorkflowStep.queued,
    )
    row = common.repository_row_dict(r)
    assert row["org"] == "o"
    assert row["name"] == "n"
    assert row["error"] is None
    assert row["git_provider"] == "github"


def test_repository_row_dict_with_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PREFECT_API_URL", "http://x/api")
    from ssot_mcp.config import get_settings

    get_settings.cache_clear()
    r = Repository(
        org="o",
        name="n",
        status=WorkflowStatus.failed,
        current_step=WorkflowStep.clone,
        error_code="E",
        error_message="m",
        error_detail="d",
    )
    row = common.repository_row_dict(r)
    assert row["error"] == {"code": "E", "message": "m", "detail": "d"}


def test_prefect_flow_run_url_with_id(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PREFECT_UI_URL", "https://ui.example")
    from ssot_mcp.config import get_settings

    get_settings.cache_clear()
    url = common.prefect_flow_run_url("abc-123")
    assert url.endswith("/flow-runs/flow-run/abc-123")


def test_prefect_flow_run_url_no_base(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PREFECT_UI_URL", "")
    monkeypatch.setenv("PREFECT_API_URL", "")
    from ssot_mcp.config import get_settings

    get_settings.cache_clear()
    assert common.prefect_flow_run_url("rid") == ""

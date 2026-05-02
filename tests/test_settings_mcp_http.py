from __future__ import annotations

import pytest

from ssot_mcp.config import Settings


@pytest.fixture(autouse=True)
def clear_settings_cache():
    from ssot_mcp.config import get_settings

    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_ssot_mcp_http_disabled_when_env_zero(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SSOT_MCP_HTTP_ENABLED", "0")
    assert Settings().ssot_mcp_http_enabled is False


def test_ssot_mcp_http_enabled_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SSOT_MCP_HTTP_ENABLED", "1")
    assert Settings().ssot_mcp_http_enabled is True


def test_ssot_mcp_secret_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SSOT_MCP_SECRET", "  k  ")
    assert Settings().ssot_mcp_secret == "  k  "

"""MCP Streamable HTTP is mounted under FastAPI; the session manager lifespan must run on the main app."""

from __future__ import annotations

import os

import pytest

from mcp_http_import import import_fresh_api_main


@pytest.fixture(autouse=True)
def clear_settings_cache():
    from ssot_mcp.config import get_settings

    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
    # Leave suite with HTTP MCP off and a fresh MCP stack so other tests are not stuck on a
    # consumed StreamableHTTPSessionManager.
    os.environ["SSOT_MCP_HTTP_ENABLED"] = "0"
    os.environ.pop("SSOT_MCP_SECRET", None)
    get_settings.cache_clear()
    import_fresh_api_main()
    get_settings.cache_clear()


def test_v1_mcp_post_not_404_when_http_mcp_enabled(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    monkeypatch.setenv("SSOT_MCP_HTTP_ENABLED", "1")
    root = tmp_path / "data"
    root.mkdir()
    monkeypatch.setenv("DATA_ROOT", str(root))
    monkeypatch.setenv("CHROMA_PATH", str(tmp_path / "chroma"))
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'mcp_http.db'}")
    monkeypatch.setenv("SSOT_MCP_DISABLE_RESUME", "1")

    api_main = import_fresh_api_main()
    from fastapi.testclient import TestClient

    with TestClient(api_main.app) as client:
        r = client.post(
            "/v1/mcp",
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "pytest", "version": "0"},
                },
            },
            headers={"Accept": "application/json, text/event-stream"},
        )
    assert r.status_code not in (404, 421), r.text

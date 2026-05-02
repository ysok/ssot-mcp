"""HTTP MCP with SSOT_MCP_SECRET requires Cursor (or any client) to send the key."""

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
    os.environ["SSOT_MCP_HTTP_ENABLED"] = "0"
    os.environ.pop("SSOT_MCP_SECRET", None)
    get_settings.cache_clear()
    import_fresh_api_main()
    get_settings.cache_clear()


def test_v1_mcp_401_without_secret_when_mcp_secret_set(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    monkeypatch.setenv("SSOT_MCP_HTTP_ENABLED", "1")
    monkeypatch.setenv("SSOT_MCP_SECRET", "cursor-shared-key")
    root = tmp_path / "data"
    root.mkdir()
    monkeypatch.setenv("DATA_ROOT", str(root))
    monkeypatch.setenv("CHROMA_PATH", str(tmp_path / "chroma"))
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'mcp_secret.db'}")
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
    assert r.status_code == 401, r.text


def test_v1_mcp_accepts_bearer_when_mcp_secret_set(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    monkeypatch.setenv("SSOT_MCP_HTTP_ENABLED", "1")
    monkeypatch.setenv("SSOT_MCP_SECRET", "cursor-shared-key")
    root = tmp_path / "data"
    root.mkdir()
    monkeypatch.setenv("DATA_ROOT", str(root))
    monkeypatch.setenv("CHROMA_PATH", str(tmp_path / "chroma"))
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'mcp_secret2.db'}")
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
            headers={
                "Accept": "application/json, text/event-stream",
                "Authorization": "Bearer cursor-shared-key",
            },
        )
    assert r.status_code not in (404, 401), r.text

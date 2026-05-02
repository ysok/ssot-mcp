"""MCP HTTP shared-secret ASGI gate."""

from __future__ import annotations

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route
from starlette.testclient import TestClient

from ssot_mcp.api.mcp_http_key_asgi import mcp_http_request_authorized, wrap_mcp_asgi_with_secret


def _scope(
    *,
    method: str = "GET",
    path: str = "/mcp",
    headers: list[tuple[bytes, bytes]] | None = None,
) -> dict:
    return {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": method,
        "path": path,
        "raw_path": path.encode(),
        "root_path": "",
        "scheme": "http",
        "query_string": b"",
        "headers": headers or [],
        "client": ("127.0.0.1", 12345),
        "server": ("127.0.0.1", 80),
    }


def test_mcp_http_request_authorized_bearer() -> None:
    sec = "my-secret-token"
    h = [(b"authorization", f"Bearer {sec}".encode())]
    assert mcp_http_request_authorized(_scope(headers=h), sec) is True


def test_mcp_http_request_authorized_bearer_case_insensitive_scheme() -> None:
    sec = "x"
    h = [(b"authorization", b"bEaReR x")]
    assert mcp_http_request_authorized(_scope(headers=h), sec) is True


def test_mcp_http_request_authorized_custom_header() -> None:
    sec = "abc123"
    h = [(b"x-ssot-mcp-key", sec.encode())]
    assert mcp_http_request_authorized(_scope(headers=h), sec) is True


def test_mcp_http_request_authorized_prefers_bearer_over_custom_when_both_set() -> None:
    """Bearer wins so a stray X header cannot override."""
    h = [
        (b"authorization", b"Bearer correct"),
        (b"x-ssot-mcp-key", b"wrong"),
    ]
    assert mcp_http_request_authorized(_scope(headers=h), "correct") is True


def test_mcp_http_request_authorized_rejects_wrong_secret() -> None:
    h = [(b"authorization", b"Bearer nope")]
    assert mcp_http_request_authorized(_scope(headers=h), "yes") is False


def test_mcp_http_request_authorized_rejects_missing() -> None:
    assert mcp_http_request_authorized(_scope(headers=[]), "secret") is False


def test_mcp_http_request_authorized_non_http_scope() -> None:
    assert mcp_http_request_authorized({"type": "lifespan"}, "x") is True


def test_wrap_mcp_asgi_empty_secret_returns_same_callable() -> None:
    async def app(scope, receive, send):
        pass

    assert wrap_mcp_asgi_with_secret(app, "") is app
    assert wrap_mcp_asgi_with_secret(app, "   ") is app


def test_wrap_mcp_asgi_integration() -> None:
    async def endpoint(_request: Request) -> JSONResponse:
        return JSONResponse({"ok": True})

    inner = Starlette(routes=[Route("/mcp", endpoint)])
    wrapped = wrap_mcp_asgi_with_secret(inner, "gate-key")

    with TestClient(wrapped) as client:
        assert client.get("/mcp").status_code == 401
        r = client.get("/mcp", headers={"Authorization": "Bearer gate-key"})
        assert r.status_code == 200
        assert r.json() == {"ok": True}
        r2 = client.get("/mcp", headers={"X-SSOT-MCP-Key": "gate-key"})
        assert r2.status_code == 200

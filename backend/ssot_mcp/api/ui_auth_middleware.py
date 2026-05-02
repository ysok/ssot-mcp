"""Optional JWT gate for dashboard HTTP routes (not MCP ``/v1``)."""

from __future__ import annotations

import json

from starlette.types import ASGIApp, Receive, Scope, Send

from ssot_mcp.api.auth_core import token_from_authorization_header, validate_token_string
from ssot_mcp.api.mcp_http_key_asgi import mcp_http_request_authorized
from ssot_mcp.config import get_settings


def _path_exempt_from_ui_auth(path: str) -> bool:
    if path == "/health":
        return True
    if path in ("/auth/config", "/auth/login", "/auth/bootstrap-status", "/auth/bootstrap"):
        return True
    if path.startswith("/docs") or path.startswith("/redoc") or path == "/openapi.json":
        return True
    # Streamable MCP mount (optional SSOT_MCP_SECRET on that sub-app).
    if path.startswith("/v1"):
        return True
    return False


async def _send_json(send: Send, status: int, body: dict) -> None:
    raw = json.dumps(body).encode("utf-8")
    await send(
        {
            "type": "http.response.start",
            "status": status,
            "headers": [
                (b"content-type", b"application/json; charset=utf-8"),
                (b"content-length", str(len(raw)).encode("ascii")),
            ],
        }
    )
    await send({"type": "http.response.body", "body": raw, "more_body": False})


def wrap_app_with_optional_ui_auth(app: ASGIApp) -> ASGIApp:
    settings = get_settings()
    if not settings.ssot_mcp_ui_auth_enabled:
        return app

    async def middleware(scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await app(scope, receive, send)
            return
        method = scope.get("method", "GET")
        if method == "OPTIONS":
            await app(scope, receive, send)
            return
        path = scope.get("path") or ""
        if _path_exempt_from_ui_auth(path):
            await app(scope, receive, send)
            return
        headers = scope.get("headers") or []
        auth_val: str | None = None
        for k, v in headers:
            if k.lower() == b"authorization":
                auth_val = v.decode("latin-1")
                break
        s = get_settings()
        tok = token_from_authorization_header(auth_val)
        if tok and validate_token_string(tok, s):
            await app(scope, receive, send)
            return
        mcp_secret = (s.ssot_mcp_secret or "").strip()
        if mcp_secret and mcp_http_request_authorized(scope, mcp_secret):
            await app(scope, receive, send)
            return
        await _send_json(send, 401, {"detail": "Not authenticated"})

    return middleware

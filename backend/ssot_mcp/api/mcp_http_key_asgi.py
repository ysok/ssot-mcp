"""Optional shared secret for Streamable HTTP MCP (mounted at ``/v1/mcp``)."""

from __future__ import annotations

import secrets

from starlette.types import ASGIApp, Receive, Scope, Send

_MCP_KEY_HEADER = b"x-ssot-mcp-key"
_AUTH_HEADER = b"authorization"


def _header_value(scope: Scope, name: bytes) -> str | None:
    for k, v in scope.get("headers") or []:
        if k.lower() == name:
            return v.decode("latin-1")
    return None


def _bearer_token(authorization: str | None) -> str | None:
    if not authorization:
        return None
    parts = authorization.split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    t = parts[1].strip()
    return t or None


def mcp_http_request_authorized(scope: Scope, secret: str) -> bool:
    """Return True if the HTTP scope carries a valid MCP secret (Bearer or custom header)."""
    if scope["type"] != "http":
        return True
    bearer = _bearer_token(_header_value(scope, _AUTH_HEADER))
    custom = _header_value(scope, _MCP_KEY_HEADER)
    provided = bearer if bearer is not None else (custom.strip() if custom else None)
    if provided is None:
        return False
    if len(provided) != len(secret):
        return False
    return secrets.compare_digest(provided, secret)


async def _send_401(send: Send) -> None:
    body = b'{"detail":"invalid or missing MCP authorization"}'
    await send(
        {
            "type": "http.response.start",
            "status": 401,
            "headers": [
                (b"content-type", b"application/json; charset=utf-8"),
                (b"content-length", str(len(body)).encode("ascii")),
                (b"www-authenticate", b'Bearer realm="ssot-mcp"'),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body, "more_body": False})


def wrap_mcp_asgi_with_secret(app: ASGIApp, secret: str) -> ASGIApp:
    """Wrap a Starlette MCP sub-app so every HTTP request must present ``secret``."""
    s = secret.strip()
    if not s:
        return app

    async def middleware(scope: Scope, receive: Receive, send: Send) -> None:
        if not mcp_http_request_authorized(scope, s):
            await _send_401(send)
            return
        await app(scope, receive, send)

    return middleware

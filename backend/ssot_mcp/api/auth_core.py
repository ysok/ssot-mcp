"""JWT issuance and verification for optional dashboard UI auth."""

from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from jwt import InvalidTokenError

from ssot_mcp.config import Settings


def issue_access_token(*, subject: str, secret: str, ttl_hours: int = 24) -> str:
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": subject,
        "iat": int(now.timestamp()),
        "exp": now + timedelta(hours=ttl_hours),
    }
    return jwt.encode(payload, secret, algorithm="HS256")


def decode_access_token(token: str, secret: str) -> dict[str, Any]:
    return jwt.decode(token, secret, algorithms=["HS256"])


def token_from_authorization_header(value: str | None) -> str | None:
    if not value:
        return None
    parts = value.split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    t = parts[1].strip()
    return t or None


def verify_ui_credentials(username: str, password: str, settings: Settings) -> bool:
    """Validate username/password against configured operator credentials."""
    u = (settings.ssot_mcp_ui_username or "").strip()
    if not u or username != u:
        return False
    pw_plain = (settings.ssot_mcp_ui_password or "").strip()
    pw_hash = (settings.ssot_mcp_ui_password_bcrypt or "").strip()
    if pw_hash:
        try:
            import bcrypt

            return bool(bcrypt.checkpw(password.encode("utf-8"), pw_hash.encode("ascii")))
        except Exception:
            return False
    if pw_plain:
        return secrets.compare_digest(password, pw_plain)
    return False


def ui_credentials_need_bootstrap(settings: Settings) -> bool:
    """
    True when UI auth is enabled but operator credentials are not yet usable
    (missing username or neither bcrypt nor plaintext password).
    """
    if not settings.ssot_mcp_ui_auth_enabled:
        return False
    u = (settings.ssot_mcp_ui_username or "").strip()
    pw_plain = (settings.ssot_mcp_ui_password or "").strip()
    pw_hash = (settings.ssot_mcp_ui_password_bcrypt or "").strip()
    return not (u and (pw_hash or pw_plain))


def validate_token_string(token: str, settings: Settings) -> bool:
    secret = (settings.ssot_mcp_ui_jwt_secret or "").strip()
    if not secret:
        return False
    try:
        decode_access_token(token, secret)
        return True
    except InvalidTokenError:
        return False

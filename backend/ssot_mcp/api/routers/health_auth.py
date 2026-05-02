from __future__ import annotations

import os
import secrets
from typing import Any

import bcrypt
from fastapi import APIRouter, HTTPException

from ssot_mcp.api.auth_core import issue_access_token, ui_credentials_need_bootstrap, verify_ui_credentials
from ssot_mcp.api.schemas import LoginBody, UiBootstrapBody
from ssot_mcp.api.setup_checks import build_setup_status
from ssot_mcp.config import Settings, get_settings
from ssot_mcp.services.dotenv_tokens import resolve_dotenv_path
from ssot_mcp.services.dotenv_ui_credentials import merge_ui_credentials_dotenv_file

router = APIRouter(tags=["health-auth"])


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/auth/config")
def auth_config() -> dict[str, Any]:
    s = get_settings()
    out: dict[str, Any] = {"auth_enabled": bool(s.ssot_mcp_ui_auth_enabled)}
    if s.ssot_mcp_ui_auth_enabled:
        out["jwt_ttl_hours"] = int(s.ssot_mcp_ui_jwt_ttl_hours)
    return out


@router.post("/auth/login")
def auth_login(body: LoginBody) -> dict[str, Any]:
    s = get_settings()
    if not s.ssot_mcp_ui_auth_enabled:
        raise HTTPException(400, "UI authentication is not enabled (set SSOT_MCP_UI_AUTH_ENABLED=1).")
    if not (s.ssot_mcp_ui_username or "").strip():
        raise HTTPException(503, "SSOT_MCP_UI_USERNAME is not set.")
    if not verify_ui_credentials(body.username, body.password, s):
        raise HTTPException(401, "Invalid username or password")
    secret = (s.ssot_mcp_ui_jwt_secret or "").strip()
    if len(secret) < 16:
        raise HTTPException(
            503,
            "SSOT_MCP_UI_JWT_SECRET must be set to at least 16 characters when UI auth is enabled.",
        )
    ttl = int(s.ssot_mcp_ui_jwt_ttl_hours)
    token = issue_access_token(
        subject=(s.ssot_mcp_ui_username or "").strip(),
        secret=secret,
        ttl_hours=ttl,
    )
    return {"access_token": token, "token_type": "bearer", "expires_in": ttl * 3600}


@router.get("/auth/setup-status")
def auth_setup_status() -> dict[str, Any]:
    return build_setup_status(get_settings())


@router.get("/auth/bootstrap-status")
def auth_bootstrap_status() -> dict[str, Any]:
    s = get_settings()
    return {
        "auth_enabled": bool(s.ssot_mcp_ui_auth_enabled),
        "needs_bootstrap": ui_credentials_need_bootstrap(s),
    }


def _jwt_secret_for_bootstrap(s: Settings) -> tuple[str, bool]:
    """Return (secret, generated_new) for writing to ``.env`` and process env."""
    cur = (s.ssot_mcp_ui_jwt_secret or "").strip()
    if len(cur) >= 16:
        return cur, False
    return secrets.token_urlsafe(32), True


@router.post("/auth/bootstrap")
def auth_bootstrap(body: UiBootstrapBody) -> dict[str, Any]:
    """
    One-time setup when UI auth is enabled but operator credentials are missing.
    Writes bcrypt hash and username to the configured ``.env``; generates ``SSOT_MCP_UI_JWT_SECRET`` if absent/short.
    """
    s = get_settings()
    if not s.ssot_mcp_ui_auth_enabled:
        raise HTTPException(400, "UI authentication is not enabled (set SSOT_MCP_UI_AUTH_ENABLED=1).")
    if not ui_credentials_need_bootstrap(s):
        raise HTTPException(403, "UI credentials are already configured.")

    username = body.username.strip()
    if not username:
        raise HTTPException(400, "Username is required.")

    pw_hash = bcrypt.hashpw(body.password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("ascii")
    jwt_secret, _gen = _jwt_secret_for_bootstrap(s)

    path = resolve_dotenv_path()
    try:
        merge_ui_credentials_dotenv_file(
            path,
            username=username,
            password_bcrypt=pw_hash,
            jwt_secret=jwt_secret,
        )
    except OSError as exc:
        raise HTTPException(500, f"Could not write .env file ({path}): {exc}") from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    os.environ["SSOT_MCP_UI_USERNAME"] = username
    os.environ["SSOT_MCP_UI_PASSWORD_BCRYPT"] = pw_hash
    os.environ["SSOT_MCP_UI_PASSWORD"] = ""
    os.environ["SSOT_MCP_UI_JWT_SECRET"] = jwt_secret
    get_settings.cache_clear()
    s2 = get_settings()
    ttl = int(s2.ssot_mcp_ui_jwt_ttl_hours)
    token = issue_access_token(subject=username, secret=jwt_secret, ttl_hours=ttl)
    return {
        "saved": True,
        "access_token": token,
        "token_type": "bearer",
        "expires_in": ttl * 3600,
    }

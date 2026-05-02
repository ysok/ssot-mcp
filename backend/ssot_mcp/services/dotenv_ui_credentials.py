"""Merge dashboard UI credential assignments into a ``.env`` file (preserve unrelated lines)."""

from __future__ import annotations

from pathlib import Path

from ssot_mcp.services.dotenv_tokens import quote_env_value

MANAGED_UI_KEYS: frozenset[str] = frozenset(
    {
        "SSOT_MCP_UI_USERNAME",
        "SSOT_MCP_UI_PASSWORD_BCRYPT",
        "SSOT_MCP_UI_PASSWORD",
        "SSOT_MCP_UI_JWT_SECRET",
    }
)


def _line_managed_key(line: str) -> str | None:
    s = line.strip()
    if not s or s.startswith("#"):
        return None
    if "=" not in s:
        return None
    k = s.split("=", 1)[0].strip()
    return k if k in MANAGED_UI_KEYS else None


def merge_ui_credentials_dotenv_file(
    path: Path,
    *,
    username: str,
    password_bcrypt: str,
    jwt_secret: str,
) -> None:
    """
    Write UI operator fields into ``path``, removing prior assignments for managed keys.

    Clears ``SSOT_MCP_UI_PASSWORD`` (plaintext) when setting bcrypt. ``jwt_secret`` must be at least 16 chars.
    """
    if len(jwt_secret) < 16:
        raise ValueError("jwt_secret must be at least 16 characters")

    preserved: list[str] = []
    if path.is_file():
        for raw in path.read_text(encoding="utf-8").splitlines():
            if _line_managed_key(raw) is not None:
                continue
            preserved.append(raw)
    while preserved and preserved[-1].strip() == "":
        preserved.pop()

    lines = preserved[:]
    if lines and any(s.strip() for s in lines):
        lines.append("")
    lines.append(f"SSOT_MCP_UI_USERNAME={quote_env_value(username)}")
    lines.append(f"SSOT_MCP_UI_PASSWORD_BCRYPT={quote_env_value(password_bcrypt)}")
    lines.append("SSOT_MCP_UI_PASSWORD=")
    lines.append(f"SSOT_MCP_UI_JWT_SECRET={quote_env_value(jwt_secret)}")

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

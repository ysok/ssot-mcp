"""Dashboard: read token configuration flags and save tokens into ``.env``."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from ssot_mcp.config import get_settings
from ssot_mcp.services.dotenv_tokens import merge_token_env_file, resolve_dotenv_path
from ssot_mcp.services.runtime_tokens import apply_token_values_to_process_env

router = APIRouter(tags=["settings"])

_JSON_TO_ENV: dict[str, str] = {
    "github_token": "GITHUB_TOKEN",
    "gitlab_token": "GITLAB_TOKEN",
    "hf_token": "HF_TOKEN",
}


def _token_last4(raw: str | None) -> str:
    """Suffix for masked display (never the full secret)."""
    t = (raw or "").strip()
    if not t:
        return ""
    return t[-4:] if len(t) >= 4 else t


@router.get("/settings/tokens")
def get_token_settings() -> dict[str, bool | str]:
    s = get_settings()
    gh = (s.github_token or "").strip()
    gl = (s.gitlab_token or "").strip()
    hf = (s.hf_token or "").strip()
    return {
        "github_token_configured": bool(gh),
        "gitlab_token_configured": bool(gl),
        "hf_token_configured": bool(hf),
        "github_token_last4": _token_last4(s.github_token),
        "gitlab_token_last4": _token_last4(s.gitlab_token),
        "hf_token_last4": _token_last4(s.hf_token),
    }


@router.put("/settings/tokens")
async def put_token_settings(request: Request) -> dict[str, bool]:
    try:
        data = await request.json()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, "Request body must be JSON") from exc
    if not isinstance(data, dict):
        raise HTTPException(400, "JSON object required")

    updates: dict[str, str] = {}
    for jkey, ekey in _JSON_TO_ENV.items():
        if jkey not in data:
            continue
        val = data[jkey]
        if val is None:
            updates[ekey] = ""
        elif isinstance(val, str):
            updates[ekey] = val.strip()
        else:
            raise HTTPException(400, f"{jkey} must be a string or null")

    if not updates:
        raise HTTPException(400, "Provide at least one of: github_token, gitlab_token, hf_token")

    path = resolve_dotenv_path()
    try:
        merged = merge_token_env_file(path, updates)
    except OSError as exc:
        raise HTTPException(500, f"Could not write .env file ({path}): {exc}") from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    apply_token_values_to_process_env(merged)
    return {"saved": True}

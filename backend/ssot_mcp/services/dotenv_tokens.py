"""Read/write provider tokens in a ``.env`` file without dropping unrelated lines."""

from __future__ import annotations

import os
import re
from pathlib import Path

TOKEN_KEYS: tuple[str, ...] = ("GITHUB_TOKEN", "GITLAB_TOKEN", "HF_TOKEN")

_safe_unquoted = re.compile(r"^[A-Za-z0-9_./:=+\-]+$")


def _dotenv_path_candidates() -> list[Path]:
    """
    Possible ``.env`` locations when ``SSOT_MCP_DOTENV_PATH`` is unset.

    Prefer the repo-root file when the process cwd is ``backend/`` or ``worker/`` (common for
    ``uvicorn`` / IDE runs). For other layouts set ``SSOT_MCP_DOTENV_PATH`` explicitly.
    """
    cwd = Path.cwd().resolve()
    seen: set[Path] = set()
    out: list[Path] = []

    def add(p: Path) -> None:
        r = p.resolve()
        if r not in seen:
            seen.add(r)
            out.append(r)

    if cwd.name in ("backend", "worker"):
        add(cwd.parent / ".env")
    add(cwd / ".env")
    return out


def resolve_dotenv_path() -> Path:
    from ssot_mcp.config import get_settings

    raw = (get_settings().ssot_mcp_dotenv_path or "").strip()
    if raw:
        return Path(raw).expanduser().resolve()
    for candidate in _dotenv_path_candidates():
        if candidate.is_file():
            return candidate
    # No file yet: create at first candidate (repo parent first when cwd is backend/)
    return _dotenv_path_candidates()[0]


def _unquote_env_value(raw: str) -> str:
    t = raw.strip()
    if len(t) >= 2 and t[0] == t[-1] == '"':
        inner = t[1:-1]
        return inner.replace("\\n", "\n").replace('\\"', '"').replace("\\\\", "\\")
    if len(t) >= 2 and t[0] == t[-1] == "'":
        return t[1:-1].replace("\\'", "'")
    return t


def quote_env_value(v: str) -> str:
    if not v:
        return ""
    if _safe_unquoted.fullmatch(v):
        return v
    escaped = v.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return f'"{escaped}"'


def _line_token_key(line: str) -> str | None:
    s = line.strip()
    if not s or s.startswith("#"):
        return None
    if "=" not in s:
        return None
    k = s.split("=", 1)[0].strip()
    return k if k in TOKEN_KEYS else None


def read_token_values_from_file(path: Path) -> dict[str, str]:
    out = {k: "" for k in TOKEN_KEYS}
    if not path.is_file():
        return out
    for raw in path.read_text(encoding="utf-8").splitlines():
        k = _line_token_key(raw)
        if not k:
            continue
        _, _, rest = raw.partition("=")
        out[k] = _unquote_env_value(rest)
    return out


def _process_env_token_snapshot() -> dict[str, str]:
    """Current values for known token keys in this process (e.g. from the parent environment)."""
    return {k: os.environ.get(k, "") or "" for k in TOKEN_KEYS}


def merge_token_env_file(path: Path, updates: dict[str, str]) -> dict[str, str]:
    """
    Apply ``updates`` (keys subset of TOKEN_KEYS) into ``path`` and return merged values for all TOKEN_KEYS.

    Non-token lines and comments are preserved; previous TOKEN_* assignments are removed and rewritten
    as a single block at the end of the file.

    Keys **omitted** from ``updates`` keep their value from the dotenv file when present; otherwise the
    current process environment is used so saving one token (e.g. GitLab only) does not wipe GitHub
    that was never written to disk.
    """
    for k in updates:
        if k not in TOKEN_KEYS:
            raise ValueError(f"unsupported env key: {k}")

    existing_file = read_token_values_from_file(path)
    env_snapshot = _process_env_token_snapshot()
    merged: dict[str, str] = {}
    for k in TOKEN_KEYS:
        if k in updates:
            merged[k] = updates[k]
            continue
        from_file = existing_file.get(k, "")
        merged[k] = from_file if from_file else env_snapshot.get(k, "")

    preserved: list[str] = []
    if path.is_file():
        for raw in path.read_text(encoding="utf-8").splitlines():
            if _line_token_key(raw) is not None:
                continue
            preserved.append(raw)
    while preserved and preserved[-1].strip() == "":
        preserved.pop()

    lines = preserved[:]
    if lines and any(s.strip() for s in lines):
        lines.append("")
    for k in TOKEN_KEYS:
        v = merged.get(k, "")
        lines.append(f"{k}={quote_env_value(v)}")

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return merged

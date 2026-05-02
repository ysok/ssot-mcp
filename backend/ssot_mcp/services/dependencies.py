"""Lightweight dependency manifests from cloned repositories."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ssot_mcp.paths import repo_source_dir

_PREVIEW_MANIFESTS: dict[str, str] = {
    "pyproject.toml": "python",
    "go.mod": "go",
    "Cargo.toml": "cargo",
    "pom.xml": "maven",
}


def scan_dependencies(org: str, repo: str, *, git_provider: str = "github") -> dict[str, Any]:
    root = repo_source_dir(org, repo, git_provider=git_provider)
    out: dict[str, Any] = {"org": org, "repo": repo, "manifests": []}
    candidates = [
        root / "package.json",
        root / "pyproject.toml",
        root / "requirements.txt",
        root / "go.mod",
        root / "Cargo.toml",
        root / "pom.xml",
    ]
    for p in candidates:
        if not p.is_file():
            continue
        rel = p.relative_to(root).as_posix()
        try:
            raw = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        entry: dict[str, Any] = {"file": rel}
        if p.name == "package.json":
            try:
                data = json.loads(raw)
                entry["kind"] = "npm"
                entry["name"] = data.get("name")
                entry["dependencies"] = sorted((data.get("dependencies") or {}).keys())[:200]
                entry["devDependencies"] = sorted((data.get("devDependencies") or {}).keys())[:200]
            except json.JSONDecodeError:
                entry["error"] = "invalid_json"
        elif p.name == "requirements.txt":
            entry["kind"] = "pip"
            entry["lines"] = [ln.strip() for ln in raw.splitlines() if ln.strip() and not ln.strip().startswith("#")][
                :200
            ]
        elif p.name in _PREVIEW_MANIFESTS:
            entry["kind"] = _PREVIEW_MANIFESTS[p.name]
            entry["preview"] = raw[:4000]
        out["manifests"].append(entry)
    return out

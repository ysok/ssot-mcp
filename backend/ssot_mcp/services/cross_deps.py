"""Detect references from one clone to sibling repositories under the same GitHub org."""

from __future__ import annotations

import json
import logging
import re
import time
from pathlib import Path
from typing import Any

from ssot_mcp.paths import cross_deps_dir, repo_source_dir, sources_org_dir
from ssot_mcp.services.git_providers import normalize_provider
from ssot_mcp.services.gitlab_client import gitlab_hostname

_logger = logging.getLogger(__name__)


def list_sibling_repo_names(org: str, exclude_repo: str, *, git_provider: str = "github") -> set[str]:
    """Directory names under ``sources/{github|gitlab}/{org}/`` (other cloned repos on disk)."""
    root = sources_org_dir(org, git_provider=git_provider)
    if not root.is_dir():
        return set()
    return {p.name for p in root.iterdir() if p.is_dir() and p.name != exclude_repo}


def _resolve_sibling(url_repo: str, siblings: set[str]) -> str | None:
    if url_repo in siblings:
        return url_repo
    by_cf = {s.casefold(): s for s in siblings}
    return by_cf.get(url_repo.casefold())


def _append_resolved_edges(
    rx: re.Pattern[str],
    text: str,
    siblings: set[str],
    *,
    source_file: str,
    kind: str,
    seen: set[tuple[str, str, str]],
    out: list[dict[str, Any]],
) -> None:
    for m in rx.finditer(text):
        resolved = _resolve_sibling(m.group(1), siblings)
        if not resolved:
            continue
        key = (resolved, kind, source_file)
        if key in seen:
            continue
        seen.add(key)
        out.append(
            {"to": resolved, "kind": kind, "source_file": source_file, "reference": m.group(0)}
        )


def _collect_edges(
    com_rx: re.Pattern[str],
    text: str,
    siblings: set[str],
    *,
    source_file: str,
    kind: str,
    colon_rx: re.Pattern[str] | None,
    seen: set[tuple[str, str, str]],
    out: list[dict[str, Any]],
) -> None:
    """Scan text for github.com/org/repo and optional github:org/repo; dedupe by (to, kind, source_file)."""
    _append_resolved_edges(com_rx, text, siblings, source_file=source_file, kind=kind, seen=seen, out=out)
    if colon_rx is not None:
        _append_resolved_edges(colon_rx, text, siblings, source_file=source_file, kind=kind, seen=seen, out=out)


def _edges_from_go_mod(path: Path, siblings: set[str], com_rx: re.Pattern[str]) -> list[dict[str, Any]]:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    rel = path.name
    seen: set[tuple[str, str, str]] = set()
    out: list[dict[str, Any]] = []
    for line in text.splitlines():
        line = line.split("//", 1)[0].strip()
        if not line or line.startswith("module "):
            continue
        _collect_edges(com_rx, line, siblings, source_file=rel, kind="go.mod", colon_rx=None, seen=seen, out=out)
    return out


def _edges_from_requirements(path: Path, siblings: set[str], com_rx: re.Pattern[str]) -> list[dict[str, Any]]:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    rel = path.name
    seen: set[tuple[str, str, str]] = set()
    out: list[dict[str, Any]] = []
    _collect_edges(com_rx, text, siblings, source_file=rel, kind="requirements.txt", colon_rx=None, seen=seen, out=out)
    return out


def _edges_from_package_json(
    path: Path, siblings: set[str], com_rx: re.Pattern[str], colon_rx: re.Pattern[str]
) -> list[dict[str, Any]]:
    try:
        raw = path.read_text(encoding="utf-8", errors="replace")
        data = json.loads(raw)
    except (OSError, json.JSONDecodeError):
        return []
    rel = path.name
    blobs: list[str] = []
    for key in ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies"):
        block = data.get(key)
        if isinstance(block, dict):
            for v in block.values():
                if isinstance(v, str):
                    blobs.append(v)
    text = "\n".join(blobs)
    seen: set[tuple[str, str, str]] = set()
    out: list[dict[str, Any]] = []
    _collect_edges(com_rx, text, siblings, source_file=rel, kind="package.json", colon_rx=colon_rx, seen=seen, out=out)
    return out


def _edges_from_pyproject(path: Path, siblings: set[str], com_rx: re.Pattern[str]) -> list[dict[str, Any]]:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    rel = path.name
    seen: set[tuple[str, str, str]] = set()
    out: list[dict[str, Any]] = []
    _collect_edges(com_rx, text, siblings, source_file=rel, kind="pyproject.toml", colon_rx=None, seen=seen, out=out)
    return out


def compute_cross_repo_edges(
    org: str,
    repo: str,
    *,
    git_head: str,
    git_provider: str = "github",
    gitlab_base_url: str = "https://gitlab.com",
) -> dict[str, Any]:
    """
    Collect first-party edges from this repo to other repos under `org` that exist as sibling directories.

    Scans the same root-level manifest files as `scan_dependencies` (go.mod, package.json, etc.).
    """
    gp = normalize_provider(git_provider)
    root = repo_source_dir(org, repo, git_provider=gp)
    siblings = list_sibling_repo_names(org, repo, git_provider=gp)
    if gp == "github":
        com_rx = re.compile(re.escape(f"github.com/{org}/") + r"([A-Za-z0-9_.-]+)", re.IGNORECASE)
        colon_rx = re.compile(r"github:" + re.escape(org) + r"/([A-Za-z0-9_.-]+)", re.IGNORECASE)
    else:
        host = gitlab_hostname(gitlab_base_url)
        com_rx = re.compile(re.escape(f"{host}/{org}/") + r"([A-Za-z0-9_.-]+)", re.IGNORECASE)
        colon_rx = re.compile(r"gitlab:" + re.escape(org) + r"/([A-Za-z0-9_.-]+)", re.IGNORECASE)

    edges: list[dict[str, Any]] = []
    if (root / "go.mod").is_file():
        edges.extend(_edges_from_go_mod(root / "go.mod", siblings, com_rx))
    if (root / "requirements.txt").is_file():
        edges.extend(_edges_from_requirements(root / "requirements.txt", siblings, com_rx))
    if (root / "package.json").is_file():
        edges.extend(_edges_from_package_json(root / "package.json", siblings, com_rx, colon_rx))
    if (root / "pyproject.toml").is_file():
        edges.extend(_edges_from_pyproject(root / "pyproject.toml", siblings, com_rx))

    edges.sort(key=lambda e: (e["to"], e["kind"], e["source_file"], e.get("reference", "")))
    return {
        "org": org,
        "repo": repo,
        "git_head": git_head,
        "sibling_repos_scanned": sorted(siblings),
        "edges": edges,
    }


def materialize_cross_deps(
    org: str,
    repo: str,
    *,
    git_head: str,
    git_provider: str = "github",
    gitlab_base_url: str = "https://gitlab.com",
) -> Path:
    """Write `edges.json` and `cross_deps_head.txt` under cross_deps/{org}/{repo}/."""
    t0 = time.perf_counter()
    _logger.info(f"cross_deps: {org}/{repo} computing edges (sibling manifests)…")
    payload = compute_cross_repo_edges(
        org, repo, git_head=git_head, git_provider=git_provider, gitlab_base_url=gitlab_base_url
    )
    n_edge = len(payload.get("edges") or [])
    n_sib = len(payload.get("sibling_repos_scanned") or [])
    _logger.info(
        f"cross_deps: {org}/{repo} computed {n_edge} edges, {n_sib} sibling dirs in {time.perf_counter() - t0:.2f}s; "
        "writing files…"
    )
    out_dir = cross_deps_dir(org, repo, git_provider=normalize_provider(git_provider))
    out_dir.mkdir(parents=True, exist_ok=True)
    edges_path = out_dir / "edges.json"
    edges_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    (out_dir / "cross_deps_head.txt").write_text(git_head.strip() + "\n", encoding="utf-8")
    return edges_path

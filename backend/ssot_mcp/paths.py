"""Filesystem layout under DATA_ROOT (compose bind-mount)."""

from __future__ import annotations

import os
import re
from pathlib import Path

from ssot_mcp.services.git_providers import normalize_provider, sources_dir_name


def data_root() -> Path:
    return Path(os.environ.get("DATA_ROOT", "/data/app")).resolve()


def sources_org_dir(org: str, *, git_provider: str = "github") -> Path:
    return data_root() / "sources" / sources_dir_name(git_provider) / _safe_segment(org)


def sources_github_org_dir(org: str) -> Path:
    """Backward-compatible layout for GitHub-only call sites."""
    return sources_org_dir(org, git_provider="github")


def repo_source_dir(org: str, repo: str, *, git_provider: str = "github") -> Path:
    """Git working tree under ``sources/{github|gitlab|<custom>}/…``."""
    return sources_org_dir(org, git_provider=git_provider) / _safe_segment(repo)


def semantic_dir(org: str, repo: str, *, git_provider: str = "github") -> Path:
    p = sources_dir_name(git_provider)
    if p == "github":
        return data_root() / "semantic" / _safe_segment(org) / _safe_segment(repo)
    return data_root() / "semantic" / p / _safe_segment(org) / _safe_segment(repo)


def index_org_root(org: str, *, git_provider: str = "github") -> Path:
    p = sources_dir_name(git_provider)
    if p == "github":
        return data_root() / "index" / _safe_segment(org)
    return data_root() / "index" / p / _safe_segment(org)


def index_dir(org: str, repo: str, *, git_provider: str = "github") -> Path:
    return index_org_root(org, git_provider=git_provider) / _safe_segment(repo)


def chroma_path_default() -> Path:
    return Path(os.environ.get("CHROMA_PATH", str(data_root() / "chroma"))).resolve()


def collection_name(org: str, repo: str, *, git_provider: str = "github") -> str:
    """Chroma collection id; GitHub layout unchanged for existing deployments."""
    p = sources_dir_name(normalize_provider(git_provider))
    if p == "github":
        return f"{_slug(org)}_{_slug(repo)}"
    return f"{_slug(p)}_{_slug(org)}_{_slug(repo)}"


def chunk_manifest_path(org: str, repo: str, *, git_provider: str = "github") -> Path:
    return semantic_dir(org, repo, git_provider=git_provider) / "chunks.jsonl"


def head_marker_path(org: str, repo: str, *, git_provider: str = "github") -> Path:
    return semantic_dir(org, repo, git_provider=git_provider) / "git_head.txt"


def zoekt_shard_dir(org: str, repo: str, *, git_provider: str = "github") -> Path:
    return index_dir(org, repo, git_provider=git_provider) / "zoekt"


def cross_deps_dir(org: str, repo: str, *, git_provider: str = "github") -> Path:
    p = sources_dir_name(git_provider)
    if p == "github":
        return data_root() / "cross_deps" / _safe_segment(org) / _safe_segment(repo)
    return data_root() / "cross_deps" / p / _safe_segment(org) / _safe_segment(repo)


def _safe_segment(name: str) -> str:
    if not name or name.strip() in (".", ".."):
        raise ValueError("invalid path segment")
    return name.replace(os.sep, "_")


_slug_re = re.compile(r"[^a-zA-Z0-9]+")


def slug(s: str) -> str:
    t = _slug_re.sub("_", s.strip()).strip("_")
    return t or "unknown"


def _slug(s: str) -> str:
    return slug(s)

"""Git remote provider layout helpers; canonical slugs and aliases come from ``git_providers`` DB rows."""

from __future__ import annotations

import os
import re
from functools import lru_cache
from pathlib import Path

from ssot_mcp.config import get_settings
from ssot_mcp.services.git_provider_registry import (
    catalog_canonical_slugs_lower,
    catalog_reserved_slug_lowers,
    catalog_slugs_in_order,
    default_git_provider_slug,
    resolve_catalog_git_provider_slug,
)

# Provider directory under sources/ (custom slugs must match this pattern).
_SAFE_PROVIDER_SLUG = re.compile(r"^[a-z][a-z0-9_-]{0,30}$")
_CUSTOM_ENTRY = re.compile(r"^([a-z][a-z0-9_-]{0,30})\|(.+)$")


def _parse_custom_git_sources(raw: str) -> dict[str, str]:
    """
    Parse ``SSOT_MCP_CUSTOM_GIT_SOURCES``.

    Semicolon-separated entries: ``slug|https://git.example.com`` (optional path prefix on the URL).
    """
    out: dict[str, str] = {}
    s = (raw or "").strip()
    if not s:
        return out
    reserved = catalog_reserved_slug_lowers()
    for entry in s.split(";"):
        entry = entry.strip()
        if not entry:
            continue
        m = _CUSTOM_ENTRY.match(entry)
        if not m:
            continue
        slug, base = m.group(1).lower(), m.group(2).strip().rstrip("/")
        if slug in reserved:
            continue
        if not base.startswith(("http://", "https://")):
            continue
        out[slug] = base
    return out


@lru_cache
def custom_git_sources_map() -> dict[str, str]:
    """slug -> clone base URL (from settings)."""
    return _parse_custom_git_sources(get_settings().ssot_mcp_custom_git_sources)


def invalidate_custom_git_sources_cache() -> None:
    """Tests: call after changing env/settings."""
    custom_git_sources_map.cache_clear()


def custom_git_clone_base(slug: str) -> str | None:
    """HTTPS origin (and optional path prefix) for clone URLs, or None if unconfigured."""
    return custom_git_sources_map().get(slug)


def discover_provider_slugs_on_disk(sources_root: Path) -> list[str]:
    """
    Top-level folders under ``sources/`` that look like provider slugs (e.g. ``my-git``), excluding
    any slug reserved by the DB catalog. Used so Scan finds trees without ``SSOT_MCP_CUSTOM_GIT_SOURCES``.
    """
    if not sources_root.is_dir():
        return []
    reserved = catalog_reserved_slug_lowers()
    out: list[str] = []
    try:
        for p in sources_root.iterdir():
            if not p.is_dir():
                continue
            name = p.name
            if name.lower() in reserved:
                continue
            if _SAFE_PROVIDER_SLUG.match(name):
                out.append(name)
    except OSError:
        return []
    return out


def provider_slug_known_on_disk(slug: str) -> bool:
    """True if ``sources/<slug>/`` exists (custom layout already present)."""
    try:
        root = Path(os.environ.get("DATA_ROOT", "/data/app")).resolve()
        return (root / "sources" / slug).is_dir()
    except OSError:
        return False


def normalize_provider(raw: str | None) -> str:
    """
    Return provider slug for storage paths and clone.

    Built-ins and aliases resolve from the ``git_providers`` table. Custom slugs come from env and
    on-disk layout (see ``allowed_git_provider_for_api``).
    """
    if raw is None or not str(raw).strip():
        return default_git_provider_slug()
    p = str(raw).strip().lower()
    hit = resolve_catalog_git_provider_slug(p)
    if hit:
        return hit
    if p in custom_git_sources_map():
        return p
    canon_lower = catalog_canonical_slugs_lower()
    if _SAFE_PROVIDER_SLUG.match(p) and p not in canon_lower:
        return p
    return default_git_provider_slug()


def sources_dir_name(git_provider: str) -> str:
    """Directory name under ``sources/`` (catalog slug or a custom slug)."""
    return normalize_provider(git_provider)


def allowed_git_provider_for_api(raw: str) -> str:
    """
    Validate API ``git_provider`` values: catalog slugs/aliases, configured custom, or safe slug with config.

    Raises ValueError if unusable.
    """
    if not str(raw or "").strip():
        return default_git_provider_slug()
    p = str(raw).strip().lower()
    hit = resolve_catalog_git_provider_slug(p)
    if hit:
        return hit
    if not _SAFE_PROVIDER_SLUG.match(p):
        raise ValueError("invalid git_provider slug")
    if p in custom_git_sources_map():
        return p
    if provider_slug_known_on_disk(p):
        return p
    hint = ", ".join(sorted(catalog_slugs_in_order())) or "catalog"
    raise ValueError(
        f"unknown git_provider; create sources/<slug>/ on disk, add SSOT_MCP_CUSTOM_GIT_SOURCES "
        f"(slug|https://host…), or use a catalog slug ({hint})",
    )


def scan_provider_slugs(sources_root: Path | None = None) -> list[str]:
    """
    Providers to walk under ``sources/`` for local disk scan: DB catalog order, env-configured custom,
    and any extra top-level folder on disk that matches a provider slug (e.g. ``my-git``).
    """
    root = sources_root if sources_root is not None else Path(os.environ.get("DATA_ROOT", "/data/app")).resolve() / "sources"
    disk_extra = discover_provider_slugs_on_disk(root)
    base = [*catalog_slugs_in_order(), *sorted(custom_git_sources_map().keys()), *disk_extra]
    seen: set[str] = set()
    out: list[str] = []
    for s in base:
        n = normalize_provider(s)
        if n not in seen:
            seen.add(n)
            out.append(n)
    return out

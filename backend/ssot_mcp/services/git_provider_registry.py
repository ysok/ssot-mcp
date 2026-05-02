"""Read the ``git_providers`` catalog (seeded in ``init_db``)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ssot_mcp.models.db import SessionLocal
from ssot_mcp.models.git_provider import GitProvider

# lower-case key → canonical slug (DB primary key spelling)
_catalog_alias_map: dict[str, str] = {}
_catalog_slugs_ordered: list[str] = []


def clear_git_provider_catalog_cache() -> None:
    """Tests: clear in-memory maps."""
    global _catalog_alias_map, _catalog_slugs_ordered
    _catalog_alias_map = {}
    _catalog_slugs_ordered = []


def catalog_map_ready() -> bool:
    return bool(_catalog_alias_map)


def catalog_slugs_in_order() -> list[str]:
    """Canonical provider slugs in ``sort_order`` (read-only copy)."""
    ensure_git_provider_catalog_loaded()
    return list(_catalog_slugs_ordered)


def refresh_git_provider_catalog_maps(db: Session) -> None:
    global _catalog_alias_map, _catalog_slugs_ordered

    def _aliases_as_list(val: Any) -> list[str]:
        if val is None:
            return []
        if isinstance(val, list):
            return [str(x).strip() for x in val if str(x).strip()]
        if isinstance(val, str):
            import json

            try:
                parsed = json.loads(val)
            except json.JSONDecodeError:
                return []
            if isinstance(parsed, list):
                return [str(x).strip() for x in parsed if str(x).strip()]
            return []
        return []

    rows = (
        db.execute(select(GitProvider).order_by(GitProvider.sort_order.asc(), GitProvider.slug.asc()))
        .scalars()
        .all()
    )
    m: dict[str, str] = {}
    ordered: list[str] = []
    for r in rows:
        canon = (r.slug or "").strip()
        if not canon:
            continue
        ordered.append(canon)
        m[canon.lower()] = canon
        for a in _aliases_as_list(r.aliases):
            if isinstance(a, str) and (t := a.strip()):
                m[t.lower()] = canon
    _catalog_alias_map = m
    _catalog_slugs_ordered = ordered


def ensure_git_provider_catalog_loaded() -> None:
    """Load catalog maps from the app DB (worker / lazy paths)."""
    if _catalog_alias_map:
        return
    db = SessionLocal()
    try:
        refresh_git_provider_catalog_maps(db)
    finally:
        db.close()


def resolve_catalog_git_provider_slug(raw: str | None) -> str | None:
    ensure_git_provider_catalog_loaded()
    p = (raw or "").strip().lower()
    return _catalog_alias_map.get(p)


def default_git_provider_slug() -> str:
    """First catalog slug by ``sort_order``, or ``github`` if the catalog is empty."""
    ensure_git_provider_catalog_loaded()
    return _catalog_slugs_ordered[0] if _catalog_slugs_ordered else "github"


def catalog_canonical_slugs_lower() -> frozenset[str]:
    ensure_git_provider_catalog_loaded()
    return frozenset(s.lower() for s in _catalog_slugs_ordered)


def catalog_reserved_slug_lowers() -> frozenset[str]:
    """Canonical + alias keys (lowercase) reserved against ``SSOT_MCP_CUSTOM_GIT_SOURCES`` slugs."""
    ensure_git_provider_catalog_loaded()
    return frozenset(_catalog_alias_map.keys())


def canonical_catalog_provider_slug(raw: str) -> str:
    """Map UI / API spellings to catalog keys; unknown strings are lowercased as-is for DB lookup."""
    p = raw.strip().lower()
    return resolve_catalog_git_provider_slug(p) or p


def list_git_providers(db: Session) -> list[dict[str, Any]]:
    rows = db.execute(select(GitProvider).order_by(GitProvider.sort_order.asc(), GitProvider.slug.asc())).scalars().all()
    return [
        {
            "slug": r.slug,
            "label": r.label or r.slug,
            "sort_order": r.sort_order,
            "aliases": list(r.aliases or []),
            "supports_url_import": bool(r.supports_url_import),
            "force_github_org_client_parse": bool(r.force_github_org_client_parse),
        }
        for r in rows
    ]


def is_git_provider_registered(db: Session, slug: str) -> bool:
    p = canonical_catalog_provider_slug(slug)
    return (
        db.execute(select(GitProvider.slug).where(GitProvider.slug == p)).scalar_one_or_none() is not None
    )


def assert_registered_git_provider(db: Session, slug: str) -> str:
    """Return canonical catalog slug or raise ValueError."""
    p = canonical_catalog_provider_slug(slug)
    if not is_git_provider_registered(db, p):
        raise ValueError(f"unknown git_provider {slug!r}; refresh the provider list from the server")
    return p


def git_provider_supports_url_import(db: Session, canonical_slug: str) -> bool:
    row = db.get(GitProvider, canonical_slug)
    return bool(row and row.supports_url_import)


def ensure_builtin_git_providers(db: Session) -> None:
    """Upsert built-in catalog rows (aliases, flags, labels)."""
    defaults: list[dict[str, Any]] = [
        {
            "slug": "github",
            "label": "GitHub",
            "sort_order": 10,
            "aliases": ["gh"],
            "supports_url_import": True,
            "force_github_org_client_parse": True,
        },
        {
            "slug": "gitlab",
            "label": "GitLab",
            "sort_order": 20,
            "aliases": ["gl"],
            "supports_url_import": True,
            "force_github_org_client_parse": False,
        },
        {
            "slug": "bitbucket",
            "label": "Bitbucket",
            "sort_order": 30,
            "aliases": ["bb"],
            "supports_url_import": True,
            "force_github_org_client_parse": False,
        },
        {
            "slug": "gitea",
            "label": "Gitea",
            "sort_order": 40,
            "aliases": [],
            "supports_url_import": True,
            "force_github_org_client_parse": False,
        },
    ]
    for d in defaults:
        row = db.get(GitProvider, d["slug"])
        if row is None:
            db.add(GitProvider(**d))
        else:
            row.label = d["label"]
            row.sort_order = d["sort_order"]
            row.aliases = list(d["aliases"])
            row.supports_url_import = d["supports_url_import"]
            row.force_github_org_client_parse = d["force_github_org_client_parse"]
    db.commit()


def seed_default_git_providers_if_empty(db: Session) -> None:
    """Backward-compatible name: ensure catalog rows."""
    ensure_builtin_git_providers(db)

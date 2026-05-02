"""Registered Git remotes offered in the UI (seeded defaults; rows may be extended)."""

from __future__ import annotations

from sqlalchemy import JSON, Boolean, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from ssot_mcp.models.db import Base


class GitProvider(Base):
    """Catalog entry for provider slug + display label (see GET /git-providers)."""

    __tablename__ = "git_providers"

    slug: Mapped[str] = mapped_column(String(64), primary_key=True)
    label: Mapped[str] = mapped_column(String(128), default="")
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    #: Alternate slugs (e.g. ``gh`` → canonical ``github``) resolved like the primary slug.
    aliases: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    #: When true, URL-based import routes may target this provider.
    supports_url_import: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    #: Dashboard may run local GitHub-only org narrowing when this provider is explicitly selected.
    force_github_org_client_parse: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

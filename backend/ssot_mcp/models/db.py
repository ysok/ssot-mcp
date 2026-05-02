"""SQLAlchemy engine and ``SessionLocal`` for ssot-mcp application state (``DATABASE_URL``).

This URL backs the ``repositories`` table and workflow status used by the API, Prefect tasks
(``task_clone`` … ``task_cross_deps``), and ``process_repository`` flow terminal hooks. It is
independent of the Prefect *server* database. See README **Application database (DATABASE_URL)
and bulk ingest** for SQLite vs Postgres and concurrency guidance.
"""

from __future__ import annotations

import os

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


def _default_db_url() -> str:
    return os.environ.get("DATABASE_URL", "sqlite:////data/app/ssot_mcp.db")


def _sqlite_connect_args(url: str) -> dict:
    return {"check_same_thread": False} if url.startswith("sqlite") else {}


class Base(DeclarativeBase):
    pass


_engine = None
_session_factory: sessionmaker[Session] | None = None
_bound_url: str | None = None


def get_engine():
    """Lazily create (or recreate) the SQLAlchemy engine when ``DATABASE_URL`` changes."""
    global _engine, _session_factory, _bound_url
    url = _default_db_url()
    if _engine is not None and url == _bound_url:
        return _engine
    if _engine is not None:
        _engine.dispose()
    _bound_url = url
    _engine = create_engine(url, connect_args=_sqlite_connect_args(url), future=True)
    _session_factory = sessionmaker(bind=_engine, autoflush=False, autocommit=False, future=True)
    return _engine


def SessionLocal() -> Session:
    get_engine()
    assert _session_factory is not None
    return _session_factory()


def _ensure_workflow_started_at_column(engine: Engine) -> None:
    """Add ``workflow_started_at`` when upgrading an existing DB (create_all does not alter tables)."""
    insp = inspect(engine)
    if "repositories" not in insp.get_table_names():
        return
    cols = {c["name"] for c in insp.get_columns("repositories")}
    if "workflow_started_at" in cols:
        return
    dialect = engine.dialect.name
    col_sql = "TIMESTAMP WITH TIME ZONE" if dialect == "postgresql" else "DATETIME"
    with engine.begin() as conn:
        conn.execute(text(f"ALTER TABLE repositories ADD COLUMN workflow_started_at {col_sql}"))


def _ensure_git_provider_column(engine: Engine) -> None:
    """Add ``git_provider`` for GitLab / multi-host clones (default ``github`` for legacy rows)."""
    insp = inspect(engine)
    if "repositories" not in insp.get_table_names():
        return
    cols = {c["name"] for c in insp.get_columns("repositories")}
    if "git_provider" in cols:
        return
    dialect = engine.dialect.name
    col_sql = "VARCHAR(16)" if dialect == "sqlite" else "VARCHAR(16)"
    with engine.begin() as conn:
        conn.execute(text(f"ALTER TABLE repositories ADD COLUMN git_provider {col_sql} DEFAULT 'github'"))
        conn.execute(text("UPDATE repositories SET git_provider = 'github' WHERE git_provider IS NULL"))


def _ensure_queued_at_column(engine: Engine) -> None:
    """Add ``queued_at`` when upgrading; backfill from ``created_at`` so legacy rows keep sensible queue timing."""
    insp = inspect(engine)
    if "repositories" not in insp.get_table_names():
        return
    cols = {c["name"] for c in insp.get_columns("repositories")}
    if "queued_at" in cols:
        return
    dialect = engine.dialect.name
    col_sql = "TIMESTAMP WITH TIME ZONE" if dialect == "postgresql" else "DATETIME"
    with engine.begin() as conn:
        conn.execute(text(f"ALTER TABLE repositories ADD COLUMN queued_at {col_sql}"))
        conn.execute(text("UPDATE repositories SET queued_at = created_at WHERE queued_at IS NULL"))


def _ensure_git_providers_catalog_columns(engine: Engine) -> None:
    """Add ``aliases``, URL-import flags when upgrading (``create_all`` does not alter ``git_providers``)."""
    insp = inspect(engine)
    if "git_providers" not in insp.get_table_names():
        return
    cols = {c["name"] for c in insp.get_columns("git_providers")}
    dialect = engine.dialect.name
    with engine.begin() as conn:
        if "aliases" not in cols:
            if dialect == "postgresql":
                conn.execute(text("ALTER TABLE git_providers ADD COLUMN aliases JSONB DEFAULT '[]'::jsonb NOT NULL"))
            else:
                conn.execute(text("ALTER TABLE git_providers ADD COLUMN aliases TEXT DEFAULT '[]' NOT NULL"))
        if "supports_url_import" not in cols:
            if dialect == "postgresql":
                conn.execute(
                    text("ALTER TABLE git_providers ADD COLUMN supports_url_import BOOLEAN DEFAULT TRUE NOT NULL"),
                )
            else:
                conn.execute(
                    text("ALTER TABLE git_providers ADD COLUMN supports_url_import INTEGER NOT NULL DEFAULT 1"),
                )
        if "force_github_org_client_parse" not in cols:
            if dialect == "postgresql":
                conn.execute(
                    text(
                        "ALTER TABLE git_providers ADD COLUMN force_github_org_client_parse "
                        "BOOLEAN DEFAULT FALSE NOT NULL",
                    ),
                )
            else:
                conn.execute(
                    text(
                        "ALTER TABLE git_providers ADD COLUMN force_github_org_client_parse "
                        "INTEGER NOT NULL DEFAULT 0",
                    ),
                )


def init_db() -> None:
    from ssot_mcp.models.git_provider import GitProvider  # noqa: F401 — register models
    from ssot_mcp.models.repository import Repository  # noqa: F401 — register models
    from ssot_mcp.services.git_provider_registry import refresh_git_provider_catalog_maps, seed_default_git_providers_if_empty

    eng = get_engine()
    Base.metadata.create_all(bind=eng)
    _ensure_workflow_started_at_column(eng)
    _ensure_queued_at_column(eng)
    _ensure_git_provider_column(eng)
    _ensure_git_providers_catalog_columns(eng)
    s = SessionLocal()
    try:
        seed_default_git_providers_if_empty(s)
        refresh_git_provider_catalog_maps(s)
    finally:
        s.close()

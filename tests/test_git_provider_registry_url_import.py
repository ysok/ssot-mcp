from __future__ import annotations

from sqlalchemy.orm import Session

from ssot_mcp.models.git_provider import GitProvider
from ssot_mcp.services.git_provider_registry import git_provider_supports_url_import


def test_git_provider_supports_url_import_reads_row(db_session: Session) -> None:
    assert git_provider_supports_url_import(db_session, "github") is True
    row = db_session.get(GitProvider, "github")
    assert row is not None
    row.supports_url_import = False
    db_session.commit()
    assert git_provider_supports_url_import(db_session, "github") is False

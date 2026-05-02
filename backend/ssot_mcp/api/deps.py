"""FastAPI dependencies and small request validators."""

from __future__ import annotations

from collections.abc import Generator
from typing import Annotated

from fastapi import Depends, HTTPException
from sqlalchemy.orm import Session

from ssot_mcp.models.db import SessionLocal
from ssot_mcp.services.git_providers import normalize_provider
from ssot_mcp.services.github_org_slug import normalize_github_org_slug
from ssot_mcp.services.repo_urls import validate_gitlab_org_key


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


SessionDep = Annotated[Session, Depends(get_db)]


def require_org_slug(org: str) -> str:
    try:
        return normalize_github_org_slug(org)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


def require_org_scope(org: str, *, git_provider: str = "github") -> str:
    """Validate ``org`` for the given provider (GitHub/Bitbucket slug or GitLab/Gitea path)."""
    try:
        gp = normalize_provider(git_provider)
        if gp in ("gitlab", "gitea"):
            return validate_gitlab_org_key(org)
        return normalize_github_org_slug(org)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


def require_repo_name(repo: str) -> str:
    r = repo.strip()
    if not r:
        raise HTTPException(status_code=400, detail="repo is required")
    if r in (".", ".."):
        raise HTTPException(status_code=400, detail="invalid repo name")
    return r

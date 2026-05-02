"""Pydantic request/response bodies for the HTTP API."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from ssot_mcp.services.git_provider_registry import default_git_provider_slug
from ssot_mcp.services.git_providers import allowed_git_provider_for_api


class ImportOrgBody(BaseModel):
    org: str = Field(
        ...,
        examples=[
            "my-org",
            "https://github.com/my-org",
            "https://gitlab.com/acme/team",
            "acme/subgroup",
        ],
    )
    #: When set, must exist in ``git_providers`` (see GET /git-providers). Used with URL-style import.
    git_provider: str | None = None


class ImportOrgParseBody(BaseModel):
    """Preview ``import-org`` resolution (same rules as :class:`ImportOrgBody`)."""

    org: str = Field(..., min_length=1, max_length=2048)
    git_provider: str | None = None


class ImportRepoBody(BaseModel):
    org: str
    repo: str
    git_provider: str = Field(default_factory=default_git_provider_slug)

    @field_validator("git_provider")
    @classmethod
    def _git_provider_ok(cls, v: str) -> str:
        return allowed_git_provider_for_api(v)


class ImportRepoUrlBody(BaseModel):
    url: str = Field(..., min_length=1, max_length=2048)
    git_provider: str | None = None


class ImportLocalRepoItem(BaseModel):
    org: str = Field(..., min_length=1, max_length=256)
    repo: str = Field(..., min_length=1, max_length=256)
    git_provider: str = Field(default_factory=default_git_provider_slug)

    @field_validator("git_provider")
    @classmethod
    def _git_provider_ok(cls, v: str) -> str:
        return allowed_git_provider_for_api(v)


class ImportLocalReposBody(BaseModel):
    """Register and queue pipeline runs for repos already on disk under ``sources/``."""

    repos: list[ImportLocalRepoItem] = Field(default_factory=list, max_length=500)

    @model_validator(mode="after")
    def _cap(self) -> ImportLocalReposBody:
        self.repos = self.repos[:500]
        return self


class SearchBody(BaseModel):
    query: str
    mode: Literal["semantic", "lexical"] = "semantic"
    scope: Literal["org", "repo"] = "org"
    org: str
    repo: str | None = None
    git_provider: str = Field(default_factory=default_git_provider_slug)

    @field_validator("git_provider")
    @classmethod
    def _git_provider_ok(cls, v: str) -> str:
        return allowed_git_provider_for_api(v)


class PatchRepoBody(BaseModel):
    source_org: str | None = None
    source_repo: str | None = None


class StatusBatchBody(BaseModel):
    org: str
    repos: list[str] = Field(default_factory=list, max_length=100)
    git_provider: str = Field(default_factory=default_git_provider_slug)

    @field_validator("git_provider")
    @classmethod
    def _git_provider_ok(cls, v: str) -> str:
        return allowed_git_provider_for_api(v)

    @model_validator(mode="after")
    def _cap(self) -> StatusBatchBody:
        self.repos = self.repos[:100]
        return self


class LoginBody(BaseModel):
    username: str = Field(..., min_length=1, max_length=256)
    password: str = Field(..., min_length=1, max_length=4096)


class UiBootstrapBody(BaseModel):
    """First-run operator credentials; password is hashed with bcrypt server-side (never stored plaintext)."""

    username: str = Field(..., min_length=1, max_length=256)
    password: str = Field(..., min_length=10, max_length=4096)

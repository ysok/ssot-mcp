from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    data_root: str = "/data/app"
    database_url: str = "sqlite:////data/app/ssot_mcp.db"
    github_token: str = ""
    gitlab_token: str = ""
    hf_token: str = ""
    gitlab_base_url: str = Field(
        default="https://gitlab.com",
        description="GitLab instance origin (no trailing slash). Clone + API v4 use this host.",
    )
    gitlab_ssl_verify: bool = Field(
        default=True,
        description="When false (e.g. GITLAB_SSL_VERIFY=false), skip TLS certificate verification for GitLab "
        "REST calls and set GIT_SSL_NO_VERIFY for GitLab clones/pulls — for corporate self-signed certs only.",
    )
    bitbucket_username: str = Field(
        default="",
        description="Bitbucket Cloud username (with BITBUCKET_TOKEN app password for API + HTTPS clone).",
    )
    bitbucket_token: str = Field(
        default="",
        description="Bitbucket Cloud app password or API token (HTTPS + REST).",
    )
    gitea_token: str = Field(
        default="",
        description="Gitea personal access token (REST + HTTPS clone when set).",
    )
    gitea_base_url: str = Field(
        default="https://codeberg.org",
        description="Gitea instance origin (clone + /api/v1). Override for self-hosted.",
    )
    ssot_mcp_custom_git_sources: str = Field(
        default="",
        description="Extra on-disk source roots under DATA_ROOT/sources/<slug>/… and HTTPS clone bases. "
        "Format: semicolon-separated entries ``slug|https://git.example.com`` (optional path prefix on the URL). "
        "Slugs must be lowercase ``[a-z][a-z0-9_-]*`` and cannot be github or gitlab.",
    )
    ssot_mcp_custom_git_token: str = Field(
        default="",
        description="Optional HTTP token embedded in clone URLs for SSOT_MCP_CUSTOM_GIT_SOURCES hosts "
        "(GitHub-style https://TOKEN@host/...). Empty → unauthenticated clone for custom hosts.",
    )
    workflow_concurrency: int = 50
    prefect_api_url: str = "http://127.0.0.1:4200/api"
    #: Browser URL for Prefect UI (flow-run links from the API). Empty → strip trailing ``/api`` from ``prefect_api_url``.
    prefect_ui_url: str = ""
    # Prefect: `read_deployment_by_name` expects `{flow_name}/{deployment_name}` from @flow and to_deployment().
    prefect_deployment_name: str = "process_repository/process-repository"
    prefect_work_pool: str = "default"
    chroma_path: str = "/data/app/chroma"
    ssot_mcp_api_url: str = "http://127.0.0.1:8000"
    zoekt_git_index_bin: str = "zoekt-git-index"
    zoekt_search_bin: str = "zoekt"
    ssot_mcp_disable_resume: bool = Field(
        default=False,
        description="When true, skip scheduling the startup Prefect resume task (tests / special deployments).",
    )
    ssot_mcp_http_enabled: bool = Field(
        default=False,
        description="When true, mount Streamable HTTP MCP at /v1/mcp on this API (Cursor mcp.json url without stdio).",
    )
    ssot_mcp_secret: str = Field(
        default="",
        description="When non-empty, require Authorization: Bearer <secret> or X-SSOT-MCP-Key on /v1/mcp (HTTP MCP only).",
    )
    ssot_mcp_flow_timeout_seconds: int = Field(
        default=10_800,
        ge=0,
        description="Prefect wall-clock timeout for the whole process_repository flow (0 disables). "
        "Stops runs stuck with tasks Pending; raise for very large embeds.",
    )
    ssot_mcp_ui_auth_enabled: bool = Field(
        default=False,
        description="When true, require Authorization: Bearer <JWT> on API routes except /health, /auth/*, /docs, /v1/*.",
    )
    ssot_mcp_ui_username: str = Field(default="", description="Dashboard login username when UI auth is enabled.")
    ssot_mcp_ui_password: str = Field(
        default="",
        description="Plaintext dashboard password (dev only). Prefer SSOT_MCP_UI_PASSWORD_BCRYPT in production.",
    )
    ssot_mcp_ui_password_bcrypt: str = Field(
        default="",
        description="bcrypt hash of dashboard password (e.g. from python -c \"import bcrypt; print(bcrypt.hashpw(b'x', bcrypt.gensalt()).decode())\").",
    )
    ssot_mcp_ui_jwt_secret: str = Field(
        default="",
        description="HS256 secret for UI JWTs; required when SSOT_MCP_UI_AUTH_ENABLED=1.",
    )
    ssot_mcp_ui_jwt_ttl_hours: int = Field(
        default=24,
        ge=1,
        le=8760,
        description="Dashboard UI JWT access token lifetime (hours). Default 24h.",
    )
    ssot_mcp_dotenv_path: str = Field(
        default="",
        description="Absolute path to the .env file the dashboard may update (empty → $CWD/.env, or ../.env when CWD is backend/ or worker/).",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()

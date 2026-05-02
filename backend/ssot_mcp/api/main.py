from __future__ import annotations

import asyncio
import logging
import os
from contextlib import AsyncExitStack, asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from ssot_mcp.api.mcp_http_key_asgi import wrap_mcp_asgi_with_secret
from ssot_mcp.api.routers import (
    dashboard_ws,
    health_auth,
    internal_api,
    repo_import,
    repositories,
    search,
    settings_tokens,
)
from ssot_mcp.api.ui_auth_middleware import wrap_app_with_optional_ui_auth
from ssot_mcp.config import Settings, get_settings
from ssot_mcp.models.db import init_db
from ssot_mcp.services.http_client import aclose_http_async_client

# MCP Streamable HTTP: mounted sub-app lifespan is not run by FastAPI; session manager runs in our lifespan.
_streamable_mcp_session_manager: Any = None


def _ensure_runtime_directories(settings: Settings) -> None:
    """Ensure writable dirs exist before SQLite/Chroma open (fresh bind mount or new host)."""
    dr = Path(settings.data_root)
    dr.mkdir(parents=True, exist_ok=True)
    for sub in ("sources", "semantic", "index", "cross_deps"):
        (dr / sub).mkdir(parents=True, exist_ok=True)
    Path(settings.chroma_path).mkdir(parents=True, exist_ok=True)
    du = (settings.database_url or "").strip()
    if not du.lower().startswith("sqlite"):
        return
    try:
        from sqlalchemy.engine.url import make_url

        u = make_url(du)
        if u.database and u.database != ":memory:":
            Path(u.database).parent.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    os.environ.setdefault("DATA_ROOT", settings.data_root)
    os.environ.setdefault("CHROMA_PATH", settings.chroma_path)
    os.environ.setdefault("DATABASE_URL", settings.database_url)
    os.environ.setdefault("PREFECT_API_URL", settings.prefect_api_url)
    if settings.github_token:
        os.environ.setdefault("GITHUB_TOKEN", settings.github_token)
    if settings.hf_token:
        os.environ.setdefault("HF_TOKEN", settings.hf_token)
    if settings.gitlab_token:
        os.environ.setdefault("GITLAB_TOKEN", settings.gitlab_token)
    _ensure_runtime_directories(settings)
    init_db()

    async with AsyncExitStack() as stack:
        if _streamable_mcp_session_manager is not None:
            await stack.enter_async_context(_streamable_mcp_session_manager.run())

        if not settings.ssot_mcp_disable_resume:
            from ssot_mcp.api.startup_resume import run_startup_resume

            asyncio.create_task(run_startup_resume())

        yield

    await aclose_http_async_client()


_fastapi_app = FastAPI(title="SSOT MCP API", version="0.1.0", lifespan=lifespan)
_fastapi_app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

_fastapi_app.include_router(health_auth.router)
_fastapi_app.include_router(repo_import.router)
_fastapi_app.include_router(repositories.router)
_fastapi_app.include_router(search.router)
_fastapi_app.include_router(internal_api.router)
_fastapi_app.include_router(dashboard_ws.router)
_fastapi_app.include_router(settings_tokens.router)


def _mount_streamable_mcp_if_enabled() -> None:
    """Expose MCP over HTTP (Streamable HTTP) for Cursor `url` config — same tools as stdio MCP."""
    global _streamable_mcp_session_manager
    if not get_settings().ssot_mcp_http_enabled:
        return
    try:
        from ssot_mcp.mcp.server import mcp as mcp_server
    except ImportError:
        logging.getLogger(__name__).warning(
            "SSOT_MCP_HTTP_ENABLED is set but the mcp package is not installed (pip install '.[mcp]')"
        )
        return
    sub = mcp_server.streamable_http_app()
    secret = (get_settings().ssot_mcp_secret or "").strip()
    if secret:
        sub = wrap_mcp_asgi_with_secret(sub, secret)
    _streamable_mcp_session_manager = mcp_server.session_manager
    _fastapi_app.mount("/v1", sub)


_mount_streamable_mcp_if_enabled()

app = wrap_app_with_optional_ui_auth(_fastapi_app)

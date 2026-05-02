from __future__ import annotations

import importlib
import os
import sys
from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

os.environ.setdefault("SSOT_MCP_NO_PREFECT", "1")
os.environ.setdefault("SSOT_MCP_DISABLE_RESUME", "1")
# Default off so importing `ssot_mcp.api.main` during collection does not mount one-shot MCP HTTP
# (StreamableHTTPSessionManager.run() is single-use per instance). Tests that need MCP HTTP reload main.
os.environ.setdefault("SSOT_MCP_HTTP_ENABLED", "0")
os.environ.setdefault("SSOT_MCP_UI_AUTH_ENABLED", "0")


@pytest.fixture(autouse=True)
def _reset_settings_cache_after_test() -> Generator[None, None, None]:
    yield
    from ssot_mcp.config import get_settings
    from ssot_mcp.services.git_providers import invalidate_custom_git_sources_cache
    from ssot_mcp.services.http_client import reset_http_async_client_for_tests

    get_settings.cache_clear()
    invalidate_custom_git_sources_cache()
    reset_http_async_client_for_tests()


@pytest.fixture()
def tmp_data_root(tmp_path: Path) -> Generator[Path, None, None]:
    root = tmp_path / "data"
    root.mkdir()
    os.environ["DATA_ROOT"] = str(root)
    os.environ["CHROMA_PATH"] = str(root / "chroma")
    os.environ["DATABASE_URL"] = f"sqlite:///{tmp_path / 't.db'}"
    yield root


@pytest.fixture()
def db_session(tmp_data_root: Path) -> Generator[Session, None, None]:
    from ssot_mcp.models.db import SessionLocal, init_db

    init_db()
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture()
def client(tmp_path):
    from ssot_mcp.config import get_settings

    get_settings.cache_clear()
    from ssot_mcp.services.git_providers import invalidate_custom_git_sources_cache

    invalidate_custom_git_sources_cache()
    os.environ.setdefault("SSOT_MCP_NO_PREFECT", "1")
    os.environ["SSOT_MCP_DISABLE_RESUME"] = "1"
    os.environ["DATA_ROOT"] = str(tmp_path / "d")
    os.environ["CHROMA_PATH"] = str(tmp_path / "d" / "chroma")
    os.environ["DATABASE_URL"] = f"sqlite:///{tmp_path / 'db.sqlite'}"
    os.environ["SSOT_MCP_HTTP_ENABLED"] = "0"
    os.environ["SSOT_MCP_UI_AUTH_ENABLED"] = "0"
    for key in list(sys.modules):
        if key.startswith("ssot_mcp.api.routers"):
            sys.modules.pop(key, None)
    modname = "ssot_mcp.api.main"
    if modname in sys.modules:
        importlib.reload(sys.modules[modname])
    else:
        importlib.import_module(modname)
    app = sys.modules[modname].app
    from ssot_mcp.models.db import init_db

    init_db()
    with TestClient(app) as c:
        yield c

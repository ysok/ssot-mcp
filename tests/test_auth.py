"""UI JWT auth, setup checklist, and optional auth middleware."""

from __future__ import annotations

import importlib
import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ssot_mcp.api.auth_core import (
    issue_access_token,
    token_from_authorization_header,
    ui_credentials_need_bootstrap,
    validate_token_string,
    verify_ui_credentials,
)
from ssot_mcp.api.setup_checks import build_setup_status
from ssot_mcp.config import get_settings

_TEST_BCRYPT_SECRET = "secret"
_TEST_BCRYPT_HASH = (
    "$2b$12$N5EEUvR97E32Og2TntNZz.kZi7RixPLIXMDcTeo83fJc59.r/NTOm"  # bcrypt(secret)
)


@pytest.fixture(autouse=True)
def clear_settings():
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_token_from_authorization_header() -> None:
    assert token_from_authorization_header("Bearer abc") == "abc"
    assert token_from_authorization_header("bearer x") == "x"
    assert token_from_authorization_header(None) is None
    assert token_from_authorization_header("Basic x") is None


def test_issue_and_validate_token_roundtrip(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SSOT_MCP_UI_JWT_SECRET", "x" * 32)
    get_settings.cache_clear()
    s = get_settings()
    tok = issue_access_token(subject="u1", secret=s.ssot_mcp_ui_jwt_secret)
    assert validate_token_string(tok, s)
    assert not validate_token_string("bad", s)


def test_verify_ui_credentials_bcrypt(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SSOT_MCP_UI_USERNAME", "admin")
    monkeypatch.setenv("SSOT_MCP_UI_PASSWORD_BCRYPT", _TEST_BCRYPT_HASH)
    monkeypatch.delenv("SSOT_MCP_UI_PASSWORD", raising=False)
    get_settings.cache_clear()
    s = get_settings()
    assert verify_ui_credentials("admin", _TEST_BCRYPT_SECRET, s)
    assert not verify_ui_credentials("admin", "wrong", s)
    assert not verify_ui_credentials("other", _TEST_BCRYPT_SECRET, s)


def test_verify_ui_credentials_plain(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SSOT_MCP_UI_USERNAME", "u")
    monkeypatch.setenv("SSOT_MCP_UI_PASSWORD", "plain")
    monkeypatch.setenv("SSOT_MCP_UI_PASSWORD_BCRYPT", "")
    get_settings.cache_clear()
    s = get_settings()
    assert verify_ui_credentials("u", "plain", s)
    assert not verify_ui_credentials("u", "plainx", s)


def test_build_setup_status_requires_git_and_hf_tokens(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "sqlite:////tmp/x.db")
    monkeypatch.setenv("DATA_ROOT", "/tmp")
    monkeypatch.setenv("CHROMA_PATH", "/tmp/c")
    monkeypatch.setenv("PREFECT_API_URL", "http://localhost:4200/api")
    monkeypatch.setenv("PREFECT_DEPLOYMENT_NAME", "a/b")
    monkeypatch.setenv("GITHUB_TOKEN", "")
    monkeypatch.setenv("GITLAB_TOKEN", "")
    monkeypatch.setenv("HF_TOKEN", "")
    get_settings.cache_clear()
    st = build_setup_status(get_settings())
    assert st["all_required_ok"] is False
    assert st["core_tokens_ok"] is False
    assert st["any_warnings"] is False
    git_chk = next(c for c in st["checks"] if c["id"] == "git_import_token")
    assert git_chk["ok"] is False
    hf_chk = next(c for c in st["checks"] if c["id"] == "hf_token")
    assert hf_chk["ok"] is False


def test_build_setup_status_core_tokens_ok_with_gitlab_and_hf(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "sqlite:////tmp/x.db")
    monkeypatch.setenv("DATA_ROOT", "/tmp")
    monkeypatch.setenv("CHROMA_PATH", "/tmp/c")
    monkeypatch.setenv("PREFECT_API_URL", "http://localhost:4200/api")
    monkeypatch.setenv("PREFECT_DEPLOYMENT_NAME", "a/b")
    monkeypatch.setenv("GITHUB_TOKEN", "")
    monkeypatch.setenv("GITLAB_TOKEN", "glpat-test")
    monkeypatch.setenv("HF_TOKEN", "hf_test")
    get_settings.cache_clear()
    st = build_setup_status(get_settings())
    assert st["all_required_ok"] is True
    assert st["core_tokens_ok"] is True


def _reload_main(tmp_path: Path) -> None:
    os.environ.setdefault("SSOT_MCP_NO_PREFECT", "1")
    os.environ.setdefault("SSOT_MCP_DISABLE_RESUME", "1")
    os.environ.setdefault("SSOT_MCP_HTTP_ENABLED", "0")
    os.environ["DATA_ROOT"] = str(tmp_path / "d")
    os.environ["CHROMA_PATH"] = str(tmp_path / "d" / "chroma")
    os.environ["DATABASE_URL"] = f"sqlite:///{tmp_path / 'auth.db'}"
    get_settings.cache_clear()
    for key in list(sys.modules):
        if key.startswith("ssot_mcp.api.routers"):
            sys.modules.pop(key, None)
    name = "ssot_mcp.api.main"
    if name in sys.modules:
        importlib.reload(sys.modules[name])
    else:
        importlib.import_module(name)


def test_login_returns_400_when_auth_disabled(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    monkeypatch.setenv("SSOT_MCP_UI_AUTH_ENABLED", "0")
    _reload_main(tmp_path)
    from ssot_mcp.models.db import init_db

    init_db()
    from ssot_mcp.api import main as m

    with TestClient(m.app) as c:
        r = c.post("/auth/login", json={"username": "a", "password": "b"})
    assert r.status_code == 400


def test_auth_config_public(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    monkeypatch.setenv("SSOT_MCP_UI_AUTH_ENABLED", "0")
    _reload_main(tmp_path)
    from ssot_mcp.models.db import init_db

    init_db()
    from ssot_mcp.api import main as m

    with TestClient(m.app) as c:
        r = c.get("/auth/config")
    assert r.status_code == 200
    assert r.json() == {"auth_enabled": False}


def test_auth_config_includes_jwt_ttl_hours_when_auth_enabled(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    monkeypatch.setenv("SSOT_MCP_UI_AUTH_ENABLED", "1")
    monkeypatch.setenv("SSOT_MCP_UI_JWT_TTL_HOURS", "168")
    _reload_main(tmp_path)
    from ssot_mcp.models.db import init_db

    init_db()
    from ssot_mcp.api import main as m

    with TestClient(m.app) as c:
        r = c.get("/auth/config")
    assert r.status_code == 200
    assert r.json() == {"auth_enabled": True, "jwt_ttl_hours": 168}


def test_login_expires_in_matches_ttl_hours(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    monkeypatch.setenv("SSOT_MCP_UI_AUTH_ENABLED", "1")
    monkeypatch.setenv("SSOT_MCP_UI_USERNAME", "admin")
    monkeypatch.setenv("SSOT_MCP_UI_PASSWORD_BCRYPT", _TEST_BCRYPT_HASH)
    monkeypatch.setenv("SSOT_MCP_UI_JWT_SECRET", "k" * 32)
    monkeypatch.setenv("SSOT_MCP_UI_JWT_TTL_HOURS", "48")
    _reload_main(tmp_path)
    from ssot_mcp.models.db import init_db

    init_db()
    from ssot_mcp.api import main as m

    with TestClient(m.app) as c:
        lg = c.post("/auth/login", json={"username": "admin", "password": _TEST_BCRYPT_SECRET})
    assert lg.status_code == 200
    assert lg.json()["expires_in"] == 48 * 3600


def test_protected_route_401_when_auth_enabled(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    monkeypatch.setenv("SSOT_MCP_UI_AUTH_ENABLED", "1")
    monkeypatch.setenv("SSOT_MCP_UI_USERNAME", "admin")
    monkeypatch.setenv("SSOT_MCP_UI_PASSWORD_BCRYPT", _TEST_BCRYPT_HASH)
    monkeypatch.setenv("SSOT_MCP_UI_JWT_SECRET", "k" * 32)
    _reload_main(tmp_path)
    from ssot_mcp.models.db import init_db

    init_db()
    from ssot_mcp.api import main as m

    with TestClient(m.app) as c:
        r = c.get("/organizations")
    assert r.status_code == 401


def test_organizations_accepts_mcp_secret_when_ui_auth_enabled(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    monkeypatch.setenv("SSOT_MCP_UI_AUTH_ENABLED", "1")
    monkeypatch.setenv("SSOT_MCP_UI_USERNAME", "admin")
    monkeypatch.setenv("SSOT_MCP_UI_PASSWORD_BCRYPT", _TEST_BCRYPT_HASH)
    monkeypatch.setenv("SSOT_MCP_UI_JWT_SECRET", "k" * 32)
    monkeypatch.setenv("SSOT_MCP_SECRET", "machine-mcp-shared-secret")
    _reload_main(tmp_path)
    from ssot_mcp.models.db import init_db

    init_db()
    from ssot_mcp.api import main as m

    with TestClient(m.app) as c:
        r = c.get(
            "/organizations",
            headers={"Authorization": "Bearer machine-mcp-shared-secret"},
        )
        assert r.status_code == 200
        x = c.get("/organizations", headers={"X-SSOT-MCP-Key": "machine-mcp-shared-secret"})
        assert x.status_code == 200


def test_login_and_bearer_access(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    monkeypatch.setenv("SSOT_MCP_UI_AUTH_ENABLED", "1")
    monkeypatch.setenv("SSOT_MCP_UI_USERNAME", "admin")
    monkeypatch.setenv("SSOT_MCP_UI_PASSWORD_BCRYPT", _TEST_BCRYPT_HASH)
    monkeypatch.setenv("SSOT_MCP_UI_JWT_SECRET", "k" * 32)
    _reload_main(tmp_path)
    from ssot_mcp.models.db import init_db

    init_db()
    from ssot_mcp.api import main as m

    with TestClient(m.app) as c:
        bad = c.post("/auth/login", json={"username": "admin", "password": "nope"})
        assert bad.status_code == 401
        lg = c.post("/auth/login", json={"username": "admin", "password": _TEST_BCRYPT_SECRET})
        assert lg.status_code == 200
        tok = lg.json()["access_token"]
        r = c.get("/organizations", headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 200


def test_websocket_rejects_without_token_when_auth_enabled(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    monkeypatch.setenv("SSOT_MCP_UI_AUTH_ENABLED", "1")
    monkeypatch.setenv("SSOT_MCP_UI_USERNAME", "admin")
    monkeypatch.setenv("SSOT_MCP_UI_PASSWORD_BCRYPT", _TEST_BCRYPT_HASH)
    monkeypatch.setenv("SSOT_MCP_UI_JWT_SECRET", "k" * 32)
    _reload_main(tmp_path)
    from ssot_mcp.models.db import init_db

    init_db()
    from ssot_mcp.api import main as m

    with TestClient(m.app) as c:
        with pytest.raises(Exception):
            with c.websocket_connect("/ws/status"):
                pass


def test_websocket_accepts_token_query(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    monkeypatch.setenv("SSOT_MCP_UI_AUTH_ENABLED", "1")
    monkeypatch.setenv("SSOT_MCP_UI_USERNAME", "admin")
    monkeypatch.setenv("SSOT_MCP_UI_PASSWORD_BCRYPT", _TEST_BCRYPT_HASH)
    monkeypatch.setenv("SSOT_MCP_UI_JWT_SECRET", "k" * 32)
    _reload_main(tmp_path)
    from ssot_mcp.models.db import init_db

    init_db()
    from ssot_mcp.api import main as m
    from ssot_mcp.api.auth_core import issue_access_token

    tok = issue_access_token(subject="admin", secret="k" * 32)
    with TestClient(m.app) as c:
        with c.websocket_connect(f"/ws/status?token={tok}") as ws:
            ws.send_json(
                {"action": "subscribe", "all": True, "page": 1, "page_size": 50, "q": ""},
            )
            raw = ws.receive_json()
            assert raw.get("type") == "batch"


def test_ui_credentials_need_bootstrap_when_auth_enabled_but_no_operator(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SSOT_MCP_UI_AUTH_ENABLED", "1")
    # Empty env vars override any repo ``.env`` (pydantic-settings) so tests stay isolated.
    monkeypatch.setenv("SSOT_MCP_UI_USERNAME", "")
    monkeypatch.setenv("SSOT_MCP_UI_PASSWORD_BCRYPT", "")
    monkeypatch.setenv("SSOT_MCP_UI_PASSWORD", "")
    get_settings.cache_clear()
    assert ui_credentials_need_bootstrap(get_settings()) is True


def test_bootstrap_rejects_when_auth_disabled(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    monkeypatch.setenv("SSOT_MCP_UI_AUTH_ENABLED", "0")
    _reload_main(tmp_path)
    from ssot_mcp.models.db import init_db

    init_db()
    from ssot_mcp.api import main as m

    with TestClient(m.app) as c:
        r = c.post("/auth/bootstrap", json={"username": "a", "password": "1234567890"})
    assert r.status_code == 400


def test_ui_credentials_need_bootstrap_false_when_auth_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SSOT_MCP_UI_AUTH_ENABLED", "0")
    get_settings.cache_clear()
    assert ui_credentials_need_bootstrap(get_settings()) is False


def test_ui_credentials_need_bootstrap_false_when_plain_password(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SSOT_MCP_UI_AUTH_ENABLED", "1")
    monkeypatch.setenv("SSOT_MCP_UI_USERNAME", "u")
    monkeypatch.setenv("SSOT_MCP_UI_PASSWORD", "plain")
    monkeypatch.setenv("SSOT_MCP_UI_PASSWORD_BCRYPT", "")
    get_settings.cache_clear()
    assert ui_credentials_need_bootstrap(get_settings()) is False


def test_ui_credentials_need_bootstrap_false_when_bcrypt(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SSOT_MCP_UI_AUTH_ENABLED", "1")
    monkeypatch.setenv("SSOT_MCP_UI_USERNAME", "admin")
    monkeypatch.setenv("SSOT_MCP_UI_PASSWORD_BCRYPT", _TEST_BCRYPT_HASH)
    monkeypatch.setenv("SSOT_MCP_UI_PASSWORD", "")
    get_settings.cache_clear()
    assert ui_credentials_need_bootstrap(get_settings()) is False


def test_bootstrap_status_public_when_needs_setup(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    env_path = tmp_path / "boot.env"
    env_path.write_text("SSOT_MCP_UI_AUTH_ENABLED=1\n", encoding="utf-8")
    monkeypatch.setenv("SSOT_MCP_DOTENV_PATH", str(env_path))
    monkeypatch.setenv("SSOT_MCP_UI_AUTH_ENABLED", "1")
    monkeypatch.setenv("SSOT_MCP_UI_USERNAME", "")
    monkeypatch.setenv("SSOT_MCP_UI_PASSWORD_BCRYPT", "")
    monkeypatch.setenv("SSOT_MCP_UI_PASSWORD", "")
    monkeypatch.setenv("SSOT_MCP_UI_JWT_SECRET", "")
    _reload_main(tmp_path)
    from ssot_mcp.models.db import init_db

    init_db()
    from ssot_mcp.api import main as m

    with TestClient(m.app) as c:
        r = c.get("/auth/bootstrap-status")
    assert r.status_code == 200
    j = r.json()
    assert j["auth_enabled"] is True
    assert j["needs_bootstrap"] is True


def test_bootstrap_writes_benv_and_returns_token(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    env_path = tmp_path / "boot.env"
    env_path.write_text("SSOT_MCP_UI_AUTH_ENABLED=1\n", encoding="utf-8")
    monkeypatch.setenv("SSOT_MCP_DOTENV_PATH", str(env_path))
    monkeypatch.setenv("SSOT_MCP_UI_AUTH_ENABLED", "1")
    monkeypatch.setenv("SSOT_MCP_UI_USERNAME", "")
    monkeypatch.setenv("SSOT_MCP_UI_PASSWORD_BCRYPT", "")
    monkeypatch.setenv("SSOT_MCP_UI_PASSWORD", "")
    monkeypatch.setenv("SSOT_MCP_UI_JWT_SECRET", "")
    _reload_main(tmp_path)
    from ssot_mcp.models.db import init_db

    init_db()
    from ssot_mcp.api import main as m

    with TestClient(m.app) as c:
        r = c.post("/auth/bootstrap", json={"username": "newop", "password": "hunter2hunter"})
        assert r.status_code == 200
        body = r.json()
        assert body.get("saved") is True
        assert "access_token" in body

        lg = c.post("/auth/login", json={"username": "newop", "password": "hunter2hunter"})
        assert lg.status_code == 200

        r2 = c.post("/auth/bootstrap", json={"username": "x", "password": "1234567890"})
        assert r2.status_code == 403

    text = env_path.read_text(encoding="utf-8")
    assert "SSOT_MCP_UI_USERNAME=newop" in text
    assert "SSOT_MCP_UI_PASSWORD_BCRYPT=" in text
    assert "SSOT_MCP_UI_JWT_SECRET=" in text

    get_settings.cache_clear()


def test_bootstrap_status_needs_false_after_config(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    monkeypatch.setenv("SSOT_MCP_UI_AUTH_ENABLED", "1")
    monkeypatch.setenv("SSOT_MCP_UI_USERNAME", "admin")
    monkeypatch.setenv("SSOT_MCP_UI_PASSWORD_BCRYPT", _TEST_BCRYPT_HASH)
    monkeypatch.setenv("SSOT_MCP_UI_JWT_SECRET", "k" * 32)
    _reload_main(tmp_path)
    from ssot_mcp.models.db import init_db

    init_db()
    from ssot_mcp.api import main as m

    with TestClient(m.app) as c:
        r = c.get("/auth/bootstrap-status")
    assert r.status_code == 200
    assert r.json()["needs_bootstrap"] is False


def test_setup_status_requires_auth_when_enabled(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    monkeypatch.setenv("SSOT_MCP_UI_AUTH_ENABLED", "1")
    monkeypatch.setenv("SSOT_MCP_UI_USERNAME", "admin")
    monkeypatch.setenv("SSOT_MCP_UI_PASSWORD_BCRYPT", _TEST_BCRYPT_HASH)
    monkeypatch.setenv("SSOT_MCP_UI_JWT_SECRET", "k" * 32)
    _reload_main(tmp_path)
    from ssot_mcp.models.db import init_db

    init_db()
    from ssot_mcp.api import main as m

    with TestClient(m.app) as c:
        assert c.get("/auth/setup-status").status_code == 401
        lg = c.post("/auth/login", json={"username": "admin", "password": _TEST_BCRYPT_SECRET})
        tok = lg.json()["access_token"]
        st = c.get("/auth/setup-status", headers={"Authorization": f"Bearer {tok}"})
    assert st.status_code == 200
    body = st.json()
    assert "checks" in body
    assert "all_required_ok" in body
    assert "core_tokens_ok" in body

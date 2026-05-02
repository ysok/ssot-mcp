from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient


def test_get_settings_tokens(monkeypatch: pytest.MonkeyPatch, client: TestClient):
    monkeypatch.setenv("GITHUB_TOKEN", "")
    monkeypatch.setenv("GITLAB_TOKEN", "")
    monkeypatch.setenv("HF_TOKEN", "")
    from ssot_mcp.config import get_settings

    get_settings.cache_clear()
    r = client.get("/settings/tokens")
    assert r.status_code == 200
    body = r.json()
    assert body == {
        "github_token_configured": False,
        "gitlab_token_configured": False,
        "hf_token_configured": False,
        "github_token_last4": "",
        "gitlab_token_last4": "",
        "hf_token_last4": "",
    }


def test_put_settings_tokens_writes_file_and_updates_process_env(
    tmp_path, monkeypatch: pytest.MonkeyPatch, client: TestClient
):
    env_path = tmp_path / "tokens.env"
    env_path.write_text("FOO=keep\n", encoding="utf-8")
    monkeypatch.setenv("SSOT_MCP_DOTENV_PATH", str(env_path))

    from ssot_mcp.config import get_settings

    get_settings.cache_clear()

    r = client.put("/settings/tokens", json={"github_token": "ghp_unit_test", "gitlab_token": "glpat-x"})
    assert r.status_code == 200
    assert r.json() == {"saved": True}

    text = env_path.read_text(encoding="utf-8")
    assert "FOO=keep" in text
    assert "GITHUB_TOKEN=ghp_unit_test" in text
    assert "GITLAB_TOKEN=glpat-x" in text
    assert "HF_TOKEN=" in text

    assert os.environ.get("GITHUB_TOKEN") == "ghp_unit_test"
    assert os.environ.get("GITLAB_TOKEN") == "glpat-x"

    r2 = client.get("/settings/tokens")
    j2 = r2.json()
    assert j2["github_token_configured"] is True
    assert j2["gitlab_token_configured"] is True
    assert j2["github_token_last4"] == "test"
    assert j2["gitlab_token_last4"] == "at-x"


def test_put_clear_token(tmp_path, monkeypatch: pytest.MonkeyPatch, client: TestClient):
    env_path = tmp_path / "t2.env"
    env_path.write_text("GITHUB_TOKEN=old\nGITLAB_TOKEN=\nHF_TOKEN=\n", encoding="utf-8")
    monkeypatch.setenv("SSOT_MCP_DOTENV_PATH", str(env_path))
    from ssot_mcp.config import get_settings

    get_settings.cache_clear()

    r = client.put("/settings/tokens", json={"github_token": None})
    assert r.status_code == 200
    merged = env_path.read_text(encoding="utf-8")
    assert "GITHUB_TOKEN=" in merged
    assert "old" not in merged
    assert os.environ.get("GITHUB_TOKEN") == ""


def test_put_requires_at_least_one_field(client: TestClient):
    r = client.put("/settings/tokens", json={})
    assert r.status_code == 400


def test_put_gitlab_only_preserves_github_from_process_env(
    tmp_path, monkeypatch: pytest.MonkeyPatch, client: TestClient
):
    """Saving only GitLab must not clear GitHub when GitHub exists only in the process env."""
    env_path = tmp_path / "partial.env"
    env_path.write_text("FOO=keep\n", encoding="utf-8")
    monkeypatch.setenv("SSOT_MCP_DOTENV_PATH", str(env_path))
    monkeypatch.setenv("GITHUB_TOKEN", "gh_from_process_only")
    monkeypatch.setenv("GITLAB_TOKEN", "")
    monkeypatch.setenv("HF_TOKEN", "")
    from ssot_mcp.config import get_settings

    get_settings.cache_clear()
    r = client.put("/settings/tokens", json={"gitlab_token": "glpat_only"})
    assert r.status_code == 200
    text = env_path.read_text(encoding="utf-8")
    assert "FOO=keep" in text
    assert "glpat_only" in text
    assert "gh_from_process_only" in text
    assert os.environ.get("GITHUB_TOKEN") == "gh_from_process_only"
    assert os.environ.get("GITLAB_TOKEN") == "glpat_only"
    r2 = client.get("/settings/tokens")
    j2 = r2.json()
    assert j2["github_token_configured"] is True
    assert j2["gitlab_token_configured"] is True
    assert j2["github_token_last4"] == "only"
    assert j2["gitlab_token_last4"] == "only"


def test_put_gitlab_only_prefers_github_from_file_over_process_env(
    tmp_path, monkeypatch: pytest.MonkeyPatch, client: TestClient
):
    """When GitHub is on disk, it wins over a different GITHUB_TOKEN in the process."""
    env_path = tmp_path / "with_github.env"
    env_path.write_text("GITHUB_TOKEN=file_github_token\n", encoding="utf-8")
    monkeypatch.setenv("SSOT_MCP_DOTENV_PATH", str(env_path))
    monkeypatch.setenv("GITHUB_TOKEN", "proc_github_should_lose")
    monkeypatch.setenv("GITLAB_TOKEN", "")
    monkeypatch.setenv("HF_TOKEN", "")
    from ssot_mcp.config import get_settings

    get_settings.cache_clear()
    r = client.put("/settings/tokens", json={"gitlab_token": "glpat_y"})
    assert r.status_code == 200
    text = env_path.read_text(encoding="utf-8")
    assert "file_github_token" in text
    assert "proc_github_should_lose" not in text
    assert "glpat_y" in text
    assert os.environ.get("GITHUB_TOKEN") == "file_github_token"
    assert os.environ.get("GITLAB_TOKEN") == "glpat_y"

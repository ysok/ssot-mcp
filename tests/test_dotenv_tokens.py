from __future__ import annotations

from pathlib import Path

import pytest

from ssot_mcp.config import get_settings
from ssot_mcp.services.dotenv_tokens import resolve_dotenv_path


def test_resolve_dotenv_path_explicit_env(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    p = tmp_path / "custom.env"
    p.write_text("X=1\n", encoding="utf-8")
    monkeypatch.setenv("SSOT_MCP_DOTENV_PATH", str(p))
    get_settings.cache_clear()
    assert resolve_dotenv_path() == p.resolve()


def test_resolve_dotenv_path_prefers_repo_env_when_cwd_is_backend(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = tmp_path / "myrepo"
    backend = repo / "backend"
    backend.mkdir(parents=True)
    env_file = repo / ".env"
    env_file.write_text("GITHUB_TOKEN=x\n", encoding="utf-8")
    monkeypatch.chdir(backend)
    monkeypatch.delenv("SSOT_MCP_DOTENV_PATH", raising=False)
    get_settings.cache_clear()
    assert resolve_dotenv_path() == env_file.resolve()


def test_resolve_dotenv_path_cwd_dotenv_when_in_repo_root(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = tmp_path / "r2"
    repo.mkdir()
    env_file = repo / ".env"
    env_file.write_text("A=b\n", encoding="utf-8")
    monkeypatch.chdir(repo)
    monkeypatch.delenv("SSOT_MCP_DOTENV_PATH", raising=False)
    get_settings.cache_clear()
    assert resolve_dotenv_path() == env_file.resolve()


def test_resolve_dotenv_path_creates_first_candidate_when_missing(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """When no .env exists yet, return the primary write target (repo parent when cwd is backend/)."""
    repo = tmp_path / "r3"
    backend = repo / "backend"
    backend.mkdir(parents=True)
    monkeypatch.chdir(backend)
    monkeypatch.delenv("SSOT_MCP_DOTENV_PATH", raising=False)
    get_settings.cache_clear()
    expected = (repo / ".env").resolve()
    assert resolve_dotenv_path() == expected
    assert not expected.is_file()

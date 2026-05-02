from __future__ import annotations

import pytest
from pathlib import Path

from ssot_mcp.config import get_settings
from ssot_mcp.models.db import init_db
from ssot_mcp.services.git_provider_registry import (
    canonical_catalog_provider_slug,
    clear_git_provider_catalog_cache,
    resolve_catalog_git_provider_slug,
)
from ssot_mcp.services.git_providers import (
    allowed_git_provider_for_api,
    custom_git_sources_map,
    discover_provider_slugs_on_disk,
    invalidate_custom_git_sources_cache,
    normalize_provider,
    scan_provider_slugs,
)


@pytest.fixture(autouse=True)
def _git_provider_catalog_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path}/git_providers_test.sqlite")
    dr = tmp_path / "appdata"
    (dr / "sources").mkdir(parents=True)
    monkeypatch.setenv("DATA_ROOT", str(dr))
    get_settings.cache_clear()
    invalidate_custom_git_sources_cache()
    clear_git_provider_catalog_cache()
    init_db()
    yield


def test_resolve_catalog_git_provider_slug_aliases() -> None:
    assert resolve_catalog_git_provider_slug("GH") == "github"
    assert resolve_catalog_git_provider_slug("gl") == "gitlab"
    assert resolve_catalog_git_provider_slug("bb") == "bitbucket"
    assert resolve_catalog_git_provider_slug("nosuch") is None


def test_canonical_catalog_provider_slug() -> None:
    assert canonical_catalog_provider_slug("bb") == "bitbucket"
    assert canonical_catalog_provider_slug("MyTeam") == "myteam"


def test_parse_custom_git_sources_ignores_reserved_and_invalid(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(
        "SSOT_MCP_CUSTOM_GIT_SOURCES",
        "github|https://evil.com;mygit|https://git.example.com;bad;|nohost",
    )
    get_settings.cache_clear()
    invalidate_custom_git_sources_cache()
    m = custom_git_sources_map()
    assert "github" not in m
    assert m.get("mygit") == "https://git.example.com"


def test_normalize_provider_custom_when_configured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SSOT_MCP_CUSTOM_GIT_SOURCES", "mygit|https://git.example.com")
    get_settings.cache_clear()
    invalidate_custom_git_sources_cache()
    assert normalize_provider("mygit") == "mygit"
    assert normalize_provider("MYGIT") == "mygit"


def test_allowed_git_provider_accepts_custom_when_sources_folder_exists(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("SSOT_MCP_CUSTOM_GIT_SOURCES", raising=False)
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    (tmp_path / "sources" / "my-git").mkdir(parents=True)
    get_settings.cache_clear()
    invalidate_custom_git_sources_cache()
    assert allowed_git_provider_for_api("my-git") == "my-git"


def test_discover_provider_slugs_on_disk_finds_my_git(tmp_path: Path) -> None:
    (tmp_path / "sources" / "my-git" / "org").mkdir(parents=True)
    assert "my-git" in discover_provider_slugs_on_disk(tmp_path / "sources")


def test_scan_provider_slugs_includes_configured_custom(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SSOT_MCP_CUSTOM_GIT_SOURCES", "a|https://a.com;b|https://b.com")
    get_settings.cache_clear()
    invalidate_custom_git_sources_cache()
    slugs = scan_provider_slugs()
    assert slugs[:4] == ["github", "gitlab", "bitbucket", "gitea"]
    assert "a" in slugs and "b" in slugs

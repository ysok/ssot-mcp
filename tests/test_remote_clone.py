from __future__ import annotations

from urllib.parse import unquote

import pytest

from ssot_mcp.services.remote_clone import https_clone_url


def test_github_https_clone_no_token() -> None:
    u = https_clone_url(git_provider="github", org="acme", repo="proj")
    assert u == "https://github.com/acme/proj.git"


def test_github_https_clone_with_token() -> None:
    u = https_clone_url(git_provider="github", org="acme", repo="proj", github_token="ghp_x/y")
    assert u.startswith("https://")
    assert "github.com/acme/proj.git" in u
    assert "ghp_x%2Fy@" in u


def test_gitlab_https_clone_with_token() -> None:
    u = https_clone_url(
        git_provider="gitlab",
        org="g/sub",
        repo="r",
        gitlab_token="glpat=a",
        gitlab_base_url="https://gitlab.com",
    )
    assert u.startswith("https://oauth2:")
    assert "gitlab.com/g/sub/r.git" in u
    assert "glpat%3Da@" in u or unquote(u.split("@")[0]).endswith("glpat=a")


def test_gitlab_self_managed_base_with_path() -> None:
    u = https_clone_url(
        git_provider="gitlab",
        org="grp",
        repo="repo",
        gitlab_base_url="https://git.example.com/gitlab",
    )
    assert u == "https://git.example.com/gitlab/grp/repo.git"


def test_gitlab_https_clone_strips_trailing_api_v4_from_base() -> None:
    """Paste-friendly API base must not produce .../api/v4/org/repo.git (Git HTTP is not under /api/v4)."""
    u = https_clone_url(
        git_provider="gitlab",
        org="releng",
        repo="konflux-release-data",
        gitlab_token="glpat-x",
        gitlab_base_url="https://gitlab.example.com/api/v4",
    )
    assert "gitlab.example.com/releng/konflux-release-data.git" in u
    assert "/api/v4/" not in u
    assert u.startswith("https://oauth2:")


def test_bitbucket_https_clone_with_credentials() -> None:
    u = https_clone_url(
        git_provider="bitbucket",
        org="ws",
        repo="r",
        bitbucket_username="me",
        bitbucket_token="apppw",
    )
    assert "bitbucket.org/ws/r.git" in u
    assert "me:" in u and "apppw@" in u


def test_gitea_https_clone_with_token() -> None:
    u = https_clone_url(
        git_provider="gitea",
        org="o",
        repo="p",
        gitea_token="abc123",
        gitea_base_url="https://codeberg.org",
    )
    assert "codeberg.org" in u
    assert "o/p" in u or "o%2Fp" in u
    assert u.startswith("https://abc123@")


def test_custom_https_clone(monkeypatch: pytest.MonkeyPatch) -> None:
    from ssot_mcp.config import get_settings
    from ssot_mcp.services.git_providers import invalidate_custom_git_sources_cache

    monkeypatch.setenv("SSOT_MCP_CUSTOM_GIT_SOURCES", "mygit|https://git.example.com/scm")
    get_settings.cache_clear()
    invalidate_custom_git_sources_cache()
    u = https_clone_url(git_provider="mygit", org="acme", repo="proj")
    assert u == "https://git.example.com/scm/acme/proj.git"


def test_custom_https_clone_requires_config() -> None:
    from ssot_mcp.config import get_settings
    from ssot_mcp.services.git_providers import invalidate_custom_git_sources_cache

    get_settings.cache_clear()
    invalidate_custom_git_sources_cache()
    try:
        https_clone_url(git_provider="orphan", org="a", repo="b")
    except ValueError as e:
        assert "clone base URL" in str(e)
    else:
        raise AssertionError("expected ValueError")

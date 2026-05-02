from __future__ import annotations

import pytest

from ssot_mcp.services.repo_urls import normalize_import_org_input, parse_remote_repo_ref


def test_normalize_import_org_github_url() -> None:
    p, org = normalize_import_org_input("https://github.com/acme-corp")
    assert p == "github"
    assert org == "acme-corp"


def test_normalize_import_org_gitlab_url() -> None:
    p, org = normalize_import_org_input("https://gitlab.com/acme/subgroup")
    assert p == "gitlab"
    assert org == "acme/subgroup"


def test_normalize_import_org_gitlab_self_hosted_url_without_settings_host_match() -> None:
    """Corporate GitLab hostnames should parse even when GITLAB_BASE_URL is still gitlab.com."""
    p, org = normalize_import_org_input(
        "https://gitlab.example.com/releng",
        gitlab_api_host="gitlab.com",
    )
    assert p == "gitlab"
    assert org == "releng"


def test_parse_remote_repo_ref_gitlab_self_hosted_https() -> None:
    ref = parse_remote_repo_ref(
        "https://gitlab.example.com/releng/some-repo",
        gitlab_api_host="gitlab.com",
    )
    assert ref.git_provider == "gitlab"
    assert ref.org == "releng"
    assert ref.repo == "some-repo"
    assert ref.host == "gitlab.example.com"


def test_normalize_import_org_rejects_unknown_https_host() -> None:
    with pytest.raises(ValueError, match="unsupported git host"):
        normalize_import_org_input("https://unknown-git-host.example/foo/bar")


def test_normalize_import_org_bitbucket_workspace_url() -> None:
    p, org = normalize_import_org_input("https://bitbucket.org/acmeteam")
    assert p == "bitbucket"
    assert org == "acmeteam"


def test_normalize_import_org_gitea_url() -> None:
    p, org = normalize_import_org_input("https://codeberg.org/forgejo")
    assert p == "gitea"
    assert org == "forgejo"


def test_parse_remote_repo_ref_gitlab_https() -> None:
    ref = parse_remote_repo_ref("https://gitlab.com/acme/subgroup/my-proj")
    assert ref.git_provider == "gitlab"
    assert ref.org == "acme/subgroup"
    assert ref.repo == "my-proj"


def test_parse_remote_repo_ref_bitbucket_https() -> None:
    ref = parse_remote_repo_ref("https://bitbucket.org/acme/widget")
    assert ref.git_provider == "bitbucket"
    assert ref.org == "acme"
    assert ref.repo == "widget"


def test_parse_remote_repo_ref_gitea_codeberg_https() -> None:
    ref = parse_remote_repo_ref("https://codeberg.org/forgejo/forgejo")
    assert ref.git_provider == "gitea"
    assert ref.org == "forgejo"
    assert ref.repo == "forgejo"


def test_normalize_import_org_force_github_rejects_gitlab_url() -> None:
    with pytest.raises(ValueError, match="GitHub was selected"):
        normalize_import_org_input(
            "https://gitlab.com/acme/sub",
            force_git_provider="github",
        )


def test_normalize_import_org_force_gitlab_accepts_self_hosted() -> None:
    p, org = normalize_import_org_input(
        "https://gitlab.example.com/releng",
        gitlab_api_host="gitlab.com",
        force_git_provider="gitlab",
    )
    assert p == "gitlab"
    assert org == "releng"


def test_parse_remote_repo_ref_force_gitlab_rejects_github_shorthand() -> None:
    with pytest.raises(ValueError, match="GitLab import requires"):
        parse_remote_repo_ref("acme/widget", force_git_provider="gitlab")


def test_parse_remote_repo_ref_force_github_accepts_shorthand() -> None:
    ref = parse_remote_repo_ref("acme/widget", force_git_provider="github")
    assert ref.git_provider == "github"
    assert ref.org == "acme"
    assert ref.repo == "widget"


def test_parse_remote_repo_ref_force_gitlab_rejects_github_com() -> None:
    with pytest.raises(ValueError, match="GitLab was selected"):
        parse_remote_repo_ref(
            "https://github.com/acme/widget",
            force_git_provider="gitlab",
        )

import pytest

from ssot_mcp.services.github_org_slug import (
    FALLBACK_REPO_ORG,
    github_org_segment_valid_for_disk,
    github_repo_segment_valid_for_disk,
    normalize_github_org_slug,
    parse_github_repo_url,
)


def test_plain_slug():
    assert normalize_github_org_slug("kubernetes") == "kubernetes"


def test_github_disk_segment_helpers():
    assert github_org_segment_valid_for_disk("acme-corp")
    assert not github_org_segment_valid_for_disk("acme/corp")
    assert github_repo_segment_valid_for_disk("my.repo-name")
    assert not github_repo_segment_valid_for_disk("")


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("https://github.com/kubernetes", "kubernetes"),
        ("https://github.com/kubernetes/", "kubernetes"),
        ("http://www.github.com/kubernetes/repositories", "kubernetes"),
        ("github.com/kubernetes", "kubernetes"),
        ("https://github.com/orgs/kubernetes/repositories?type=source", "kubernetes"),
    ],
)
def test_urls(raw, expected):
    assert normalize_github_org_slug(raw) == expected


def test_invalid_reserved():
    with pytest.raises(ValueError):
        normalize_github_org_slug("https://github.com/settings/profile")


def test_invalid_host():
    with pytest.raises(ValueError):
        normalize_github_org_slug("https://gitlab.com/foo")


@pytest.mark.parametrize(
    "raw,org,repo",
    [
        ("https://github.com/ysok/article-summarizer", "ysok", "article-summarizer"),
        ("http://www.github.com/ysok/article-summarizer/", "ysok", "article-summarizer"),
        ("github.com/ysok/article-summarizer", "ysok", "article-summarizer"),
        (
            "https://github.com/ysok/article-summarizer/tree/main/sample",
            "ysok",
            "article-summarizer",
        ),
        ("git@github.com:ysok/article-summarizer.git", "ysok", "article-summarizer"),
        ("ysok/article-summarizer", "ysok", "article-summarizer"),
    ],
)
def test_parse_github_repo_url_common(raw, org, repo):
    assert parse_github_repo_url(raw) == (org, repo)


def test_parse_github_repo_url_empty_raises():
    with pytest.raises(ValueError, match="empty"):
        parse_github_repo_url("   ")


def test_parse_github_repo_url_non_github_fallback():
    org, repo = parse_github_repo_url("https://example.com/acme/widget")
    assert org == FALLBACK_REPO_ORG
    assert repo == "widget"


def test_parse_github_repo_url_reserved_root_fallback():
    org, repo = parse_github_repo_url("https://github.com/settings/profile")
    assert org == FALLBACK_REPO_ORG
    assert repo == "profile"

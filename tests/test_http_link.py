from __future__ import annotations

from ssot_mcp.services.http_link import link_header_next_url


def test_link_header_next_url_empty() -> None:
    assert link_header_next_url("") is None
    assert link_header_next_url("   ") is None


def test_link_header_next_url_github_style() -> None:
    h = '<https://api.github.com/orgs/acme/repos?page=2>; rel="next", <https://api.github.com/orgs/acme/repos?page=1>; rel="prev"'
    assert link_header_next_url(h) == "https://api.github.com/orgs/acme/repos?page=2"


def test_link_header_next_url_gitlab_order() -> None:
    h = '<https://gitlab.com/api/v4/groups/1/projects?page=1>; rel="prev", <https://gitlab.com/api/v4/groups/1/projects?page=2>; rel="next"'
    assert link_header_next_url(h) == "https://gitlab.com/api/v4/groups/1/projects?page=2"


def test_link_header_next_url_no_next() -> None:
    assert link_header_next_url('<https://x>; rel="prev"') is None

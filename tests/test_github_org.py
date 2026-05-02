from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from ssot_mcp.services import github_org


@pytest.mark.asyncio
async def test_list_org_repos_empty_org() -> None:
    assert await github_org.list_org_repos("   ") == []


@pytest.mark.asyncio
async def test_list_org_repos_single_page(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    body = [{"name": "a", "archived": False}, {"name": "z", "archived": True}]
    client = MagicMock()
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = body
    resp.headers = {"Link": ""}
    client.get = AsyncMock(return_value=resp)

    async def fake_get_http() -> MagicMock:
        return client

    monkeypatch.setattr(github_org, "get_http_async_client", fake_get_http)
    names = await github_org.list_org_repos("acme")
    assert names == ["a"]


@pytest.mark.asyncio
async def test_list_org_repos_pagination(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    calls = []

    async def fake_get(url, headers=None, timeout=60.0):
        calls.append(str(url))
        r = MagicMock()
        r.status_code = 200
        if "page=2" in str(url):
            r.json.return_value = [{"name": "b", "archived": False}]
            r.headers = {"Link": ""}
        else:
            r.json.return_value = [{"name": "a", "archived": False}]
            r.headers = {"Link": '<https://api.github.com/orgs/acme/repos?page=2>; rel="next"'}
        return r

    client = MagicMock()
    client.get = AsyncMock(side_effect=fake_get)

    async def fake_get_http() -> MagicMock:
        return client

    monkeypatch.setattr(github_org, "get_http_async_client", fake_get_http)
    names = await github_org.list_org_repos("acme")
    assert names == ["a", "b"]


@pytest.mark.asyncio
async def test_fetch_github_repo_404(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    client = MagicMock()
    r404 = MagicMock()
    r404.status_code = 404
    client.get = AsyncMock(return_value=r404)

    async def fake_get_http() -> MagicMock:
        return client

    monkeypatch.setattr(github_org, "get_http_async_client", fake_get_http)
    out = await github_org.fetch_github_repo("o", "r")
    assert out is None


@pytest.mark.asyncio
async def test_fetch_github_repo_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    client = MagicMock()
    rok = MagicMock()
    rok.status_code = 200
    rok.json.return_value = {"full_name": "o/r"}
    client.get = AsyncMock(return_value=rok)

    async def fake_get_http() -> MagicMock:
        return client

    monkeypatch.setattr(github_org, "get_http_async_client", fake_get_http)
    out = await github_org.fetch_github_repo("o", "r")
    assert out == {"full_name": "o/r"}


def test_github_headers_bearer_when_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "tok")
    h = github_org._github_headers()
    assert h["Authorization"] == "Bearer tok"

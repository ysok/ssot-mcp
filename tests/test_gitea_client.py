from __future__ import annotations

import httpx
import pytest

from ssot_mcp.services import gitea_client

_HttpxAsyncClient = httpx.AsyncClient


def test_gitea_api_root_and_hostname() -> None:
    assert gitea_client.gitea_api_root("") == "https://codeberg.org"
    assert gitea_client.gitea_hostname("https://codeberg.org/foo") == "codeberg.org"


@pytest.mark.asyncio
async def test_verify_gitea_org_found(monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if "/orgs/acme" in str(request.url):
            return httpx.Response(200, json={"id": 1})
        return httpx.Response(404)

    client = _HttpxAsyncClient(transport=httpx.MockTransport(handler))

    async def fake_get_http() -> httpx.AsyncClient:
        return client

    monkeypatch.setattr("ssot_mcp.services.gitea_client.get_http_async_client", fake_get_http)
    try:
        assert await gitea_client.verify_gitea_org_or_user("acme", token="t") is True
    finally:
        await client.aclose()


@pytest.mark.asyncio
async def test_verify_gitea_user_when_org_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if "/orgs/bob" in str(request.url):
            return httpx.Response(404)
        if "/users/bob" in str(request.url):
            return httpx.Response(200, json={"login": "bob"})
        return httpx.Response(404)

    client = _HttpxAsyncClient(transport=httpx.MockTransport(handler))

    async def fake_get_http() -> httpx.AsyncClient:
        return client

    monkeypatch.setattr("ssot_mcp.services.gitea_client.get_http_async_client", fake_get_http)
    try:
        assert await gitea_client.verify_gitea_org_or_user("bob", token=None) is True
    finally:
        await client.aclose()


@pytest.mark.asyncio
async def test_list_org_repos_from_org_endpoint(monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if "/orgs/org/repos" in str(request.url):
            return httpx.Response(
                200,
                json=[{"name": "pkg", "archived": False}, {"name": "skip", "archived": True}],
            )
        return httpx.Response(404)

    client = _HttpxAsyncClient(transport=httpx.MockTransport(handler))

    async def fake_get_http() -> httpx.AsyncClient:
        return client

    monkeypatch.setattr("ssot_mcp.services.gitea_client.get_http_async_client", fake_get_http)
    try:
        names = await gitea_client.list_org_or_user_repo_names("org", token="t")
        assert names == ["pkg"]
    finally:
        await client.aclose()


@pytest.mark.asyncio
async def test_fetch_gitea_repo(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _HttpxAsyncClient(
        transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"name": "r", "archived": False})),
    )

    async def fake_get_http() -> httpx.AsyncClient:
        return client

    monkeypatch.setattr("ssot_mcp.services.gitea_client.get_http_async_client", fake_get_http)
    try:
        out = await gitea_client.fetch_gitea_repo("o", "r", token="t")
        assert out and out["name"] == "r"
    finally:
        await client.aclose()


@pytest.mark.asyncio
async def test_fetch_gitea_repo_404(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _HttpxAsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(404)))

    async def fake_get_http() -> httpx.AsyncClient:
        return client

    monkeypatch.setattr("ssot_mcp.services.gitea_client.get_http_async_client", fake_get_http)
    try:
        assert await gitea_client.fetch_gitea_repo("o", "missing", token="t") is None
    finally:
        await client.aclose()

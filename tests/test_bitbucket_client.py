from __future__ import annotations

import httpx
import pytest

from ssot_mcp.services import bitbucket_client

_HttpxAsyncClient = httpx.AsyncClient


@pytest.mark.asyncio
async def test_verify_bitbucket_workspace_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert "workspaces/acme" in str(request.url)
        return httpx.Response(200, json={"slug": "acme"})

    client = _HttpxAsyncClient(transport=httpx.MockTransport(handler))

    async def fake_get_http() -> httpx.AsyncClient:
        return client

    monkeypatch.setattr("ssot_mcp.services.bitbucket_client.get_http_async_client", fake_get_http)
    try:
        assert await bitbucket_client.verify_bitbucket_workspace("acme", username="u", password="p") is True
    finally:
        await client.aclose()


@pytest.mark.asyncio
async def test_verify_bitbucket_workspace_404(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _HttpxAsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(404)))

    async def fake_get_http() -> httpx.AsyncClient:
        return client

    monkeypatch.setattr("ssot_mcp.services.bitbucket_client.get_http_async_client", fake_get_http)
    try:
        assert await bitbucket_client.verify_bitbucket_workspace("missing", username="u", password="p") is False
    finally:
        await client.aclose()


@pytest.mark.asyncio
async def test_verify_bitbucket_workspace_no_auth() -> None:
    assert await bitbucket_client.verify_bitbucket_workspace("acme", username="", password="") is False


@pytest.mark.asyncio
async def test_list_workspace_repo_slugs_skips_nested_and_non_git(monkeypatch: pytest.MonkeyPatch) -> None:
    payload = {
        "values": [
            {"slug": "top", "scm": "git", "parent": None},
            {"slug": "fork", "scm": "git", "parent": {"type": "repository"}},
            {"slug": "hgproj", "scm": "hg"},
        ],
        "next": None,
    }

    client = _HttpxAsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=payload)))

    async def fake_get_http() -> httpx.AsyncClient:
        return client

    monkeypatch.setattr("ssot_mcp.services.bitbucket_client.get_http_async_client", fake_get_http)
    try:
        names = await bitbucket_client.list_workspace_repo_slugs("ws", username="u", password="p")
        assert names == ["top"]
    finally:
        await client.aclose()


@pytest.mark.asyncio
async def test_list_workspace_repo_slugs_requires_auth() -> None:
    with pytest.raises(ValueError, match="BITBUCKET"):
        await bitbucket_client.list_workspace_repo_slugs("ws", username="", password="")


@pytest.mark.asyncio
async def test_fetch_bitbucket_repo_404(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _HttpxAsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(404)))

    async def fake_get_http() -> httpx.AsyncClient:
        return client

    monkeypatch.setattr("ssot_mcp.services.bitbucket_client.get_http_async_client", fake_get_http)
    try:
        assert await bitbucket_client.fetch_bitbucket_repo("ws", "r", username="u", password="p") is None
    finally:
        await client.aclose()


@pytest.mark.asyncio
async def test_fetch_bitbucket_repo_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _HttpxAsyncClient(
        transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"slug": "r", "scm": "git"})),
    )

    async def fake_get_http() -> httpx.AsyncClient:
        return client

    monkeypatch.setattr("ssot_mcp.services.bitbucket_client.get_http_async_client", fake_get_http)
    try:
        out = await bitbucket_client.fetch_bitbucket_repo("ws", "r", username="u", password="p")
        assert out and out["slug"] == "r"
    finally:
        await client.aclose()

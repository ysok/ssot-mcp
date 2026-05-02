from __future__ import annotations

import httpx
import pytest

from ssot_mcp.services import gitlab_client

_HttpxAsyncClient = httpx.AsyncClient


@pytest.mark.asyncio
async def test_list_group_project_names_pagination_and_archived_skip(monkeypatch: pytest.MonkeyPatch) -> None:
    pages: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        pages.append(str(request.url))
        if "page=2" in str(request.url):
            return httpx.Response(200, json=[])
        return httpx.Response(
            200,
            json=[
                {"path": "alpha", "archived": False},
                {"path": "skip-me", "archived": True},
                {"name": "beta", "archived": False},
            ],
            headers={
                "Link": '<https://gitlab.com/api/v4/groups/acme%2Fsub/projects?page=2&per_page=100>; rel="next"'
            },
        )

    transport = httpx.MockTransport(handler)
    client = _HttpxAsyncClient(transport=transport)

    async def fake_get_http(*, tls_verify: bool = True) -> httpx.AsyncClient:
        return client

    monkeypatch.setattr("ssot_mcp.services.gitlab_client.get_gitlab_http_async_client", fake_get_http)
    try:
        names = await gitlab_client.list_group_project_names(
            "acme/sub",
            token="glpat-test",
            gitlab_base_url="https://gitlab.com",
        )
        assert names == ["alpha", "beta"]
        assert any("groups/acme%2Fsub/projects" in p for p in pages)
    finally:
        await client.aclose()


@pytest.mark.asyncio
async def test_fetch_gitlab_project_404(monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404)

    client = _HttpxAsyncClient(transport=httpx.MockTransport(handler))

    async def fake_get_http(*, tls_verify: bool = True) -> httpx.AsyncClient:
        return client

    monkeypatch.setattr("ssot_mcp.services.gitlab_client.get_gitlab_http_async_client", fake_get_http)
    try:
        out = await gitlab_client.fetch_gitlab_project(
            "g/r",
            token=None,
            gitlab_base_url="https://gitlab.com/api/v4",
        )
        assert out is None
    finally:
        await client.aclose()


@pytest.mark.asyncio
async def test_fetch_gitlab_project_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert "/projects/g%2Fr" in str(request.url) or str(request.url).endswith("projects/g%2Fr")
        return httpx.Response(200, json={"id": 1, "archived": False, "path": "r"})

    client = _HttpxAsyncClient(transport=httpx.MockTransport(handler))

    async def fake_get_http(*, tls_verify: bool = True) -> httpx.AsyncClient:
        return client

    monkeypatch.setattr("ssot_mcp.services.gitlab_client.get_gitlab_http_async_client", fake_get_http)
    try:
        out = await gitlab_client.fetch_gitlab_project("g/r", gitlab_base_url="https://gitlab.com")
        assert out and out["path"] == "r"
    finally:
        await client.aclose()


@pytest.mark.asyncio
async def test_verify_gitlab_group_exists(monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if "groups/missing" in str(request.url):
            return httpx.Response(404)
        return httpx.Response(200, json={"id": 9})

    client = _HttpxAsyncClient(transport=httpx.MockTransport(handler))

    async def fake_get_http(*, tls_verify: bool = True) -> httpx.AsyncClient:
        return client

    monkeypatch.setattr("ssot_mcp.services.gitlab_client.get_gitlab_http_async_client", fake_get_http)
    try:
        assert await gitlab_client.verify_gitlab_group_exists("acme", gitlab_base_url="https://gitlab.com") is True
        assert await gitlab_client.verify_gitlab_group_exists("missing", gitlab_base_url="https://gitlab.com") is False
    finally:
        await client.aclose()


def test_gitlab_hostname() -> None:
    assert gitlab_client.gitlab_hostname("https://www.gitlab.example.com/gitlab") == "gitlab.example.com"


@pytest.mark.asyncio
async def test_gitlab_httpx_respects_gitlab_ssl_verify_false(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, bool] = {}

    class FakeClient:
        async def get(self, *args: object, **kwargs: object) -> httpx.Response:
            return httpx.Response(404)

    async def fake_get_gitlab(*, tls_verify: bool) -> FakeClient:
        seen["tls_verify"] = tls_verify
        return FakeClient()

    monkeypatch.setattr("ssot_mcp.services.gitlab_client.get_gitlab_http_async_client", fake_get_gitlab)
    monkeypatch.setenv("GITLAB_SSL_VERIFY", "false")
    from ssot_mcp.config import get_settings

    get_settings.cache_clear()
    try:
        await gitlab_client.verify_gitlab_group_exists("missing", gitlab_base_url="https://gitlab.com")
    finally:
        monkeypatch.delenv("GITLAB_SSL_VERIFY", raising=False)
        get_settings.cache_clear()
    assert seen.get("tls_verify") is False


def test_gitlab_clone_web_origin_strips_api_v4() -> None:
    assert gitlab_client.gitlab_clone_web_origin("https://gitlab.example.com/api/v4") == "https://gitlab.example.com"
    assert gitlab_client.gitlab_clone_web_origin("https://git.example.com/gitlab/API/v4") == "https://git.example.com/gitlab"


def test_gitlab_clone_web_origin_preserves_git_path_prefix() -> None:
    assert gitlab_client.gitlab_clone_web_origin("https://git.example.com/gitlab") == "https://git.example.com/gitlab"

"""MCP server: URL building and API mapping."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import httpx
import pytest

from ssot_mcp.mcp.server import (
    _api,
    _get,
    _post,
    _repositories_query_params,
    _repo_path_segment,
    dependency_information,
    fetch_file_chunks,
    lexical_search,
    list_organizations,
    list_repositories,
    org_repository_edges,
    repository_metadata,
    semantic_search,
)


def test_repo_path_segment_encodes_slashes() -> None:
    assert _repo_path_segment("a/b") == "a%2Fb"
    assert _repo_path_segment("notebooks") == "notebooks"


def test_repo_path_segment_strips_and_rejects_empty() -> None:
    assert _repo_path_segment("  x  ") == "x"
    with pytest.raises(ValueError):
        _repo_path_segment("   ")


def test_repositories_query_params_all_orgs() -> None:
    assert _repositories_query_params(None, 1, 50) == {"page": 1, "page_size": 50}
    assert _repositories_query_params("", 2, 10) == {"page": 2, "page_size": 10}


def test_repositories_query_params_with_org() -> None:
    assert _repositories_query_params("  acme  ", 1, 50) == {
        "page": 1,
        "page_size": 50,
        "org": "acme",
        "git_provider": "github",
    }


def test_repositories_query_params_page_minimum() -> None:
    assert _repositories_query_params(None, 0, 50)["page"] == 1


def test_repositories_query_params_page_size_capped() -> None:
    assert _repositories_query_params(None, 1, 999)["page_size"] == 50


def test_api_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SSOT_MCP_API_URL", "https://example.com/api/")
    assert _api() == "https://example.com/api"


@pytest.mark.asyncio
async def test_repository_metadata_calls_encoded_path() -> None:
    with patch("ssot_mcp.mcp.server._get", new_callable=AsyncMock) as m:
        m.return_value = {"org": "acme", "name": "a/b"}
        await repository_metadata("acme", "a/b")
        m.assert_awaited_once_with("/repositories/a%2Fb", {"org": "acme", "git_provider": "github"})


@pytest.mark.asyncio
async def test_list_repositories_omits_org_when_none() -> None:
    with patch("ssot_mcp.mcp.server._get", new_callable=AsyncMock) as m:
        m.return_value = {"items": [], "total": 0, "page": 1, "page_size": 50}
        await list_repositories(None, 1, 50)
        m.assert_awaited_once_with("/repositories", {"page": 1, "page_size": 50})


@pytest.mark.asyncio
async def test_list_repositories_passes_org() -> None:
    with patch("ssot_mcp.mcp.server._get", new_callable=AsyncMock) as m:
        m.return_value = {"items": [], "total": 0, "page": 1, "page_size": 50}
        await list_repositories("acme", 2, 25)
        m.assert_awaited_once_with(
            "/repositories",
            {"page": 2, "page_size": 25, "org": "acme", "git_provider": "github"},
        )


@pytest.mark.asyncio
async def test_list_organizations() -> None:
    with patch("ssot_mcp.mcp.server._get", new_callable=AsyncMock) as m:
        m.return_value = {"items": []}
        await list_organizations()
        m.assert_awaited_once_with("/organizations")


@pytest.mark.asyncio
async def test_lexical_search_org_scope() -> None:
    with patch("ssot_mcp.mcp.server._post", new_callable=AsyncMock) as m:
        m.return_value = []
        await lexical_search("acme", "foo")
        m.assert_awaited_once_with(
            "/search",
            {"query": "foo", "mode": "lexical", "org": "acme", "scope": "org", "git_provider": "github"},
        )


@pytest.mark.asyncio
async def test_lexical_search_repo_scope() -> None:
    with patch("ssot_mcp.mcp.server._post", new_callable=AsyncMock) as m:
        m.return_value = []
        await lexical_search("acme", "bar", repo="svc")
        m.assert_awaited_once_with(
            "/search",
            {
                "query": "bar",
                "mode": "lexical",
                "org": "acme",
                "scope": "repo",
                "repo": "svc",
                "git_provider": "github",
            },
        )


@pytest.mark.asyncio
async def test_semantic_search_org_scope() -> None:
    with patch("ssot_mcp.mcp.server._post", new_callable=AsyncMock) as m:
        m.return_value = []
        await semantic_search("acme", "widgets")
        m.assert_awaited_once_with(
            "/search",
            {"query": "widgets", "mode": "semantic", "org": "acme", "scope": "org", "git_provider": "github"},
        )


@pytest.mark.asyncio
async def test_semantic_search_repo_scope() -> None:
    with patch("ssot_mcp.mcp.server._post", new_callable=AsyncMock) as m:
        m.return_value = []
        await semantic_search("acme", "how auth works", repo="api")
        m.assert_awaited_once_with(
            "/search",
            {
                "query": "how auth works",
                "mode": "semantic",
                "org": "acme",
                "scope": "repo",
                "repo": "api",
                "git_provider": "github",
            },
        )


@pytest.mark.asyncio
async def test_fetch_file_chunks() -> None:
    with patch("ssot_mcp.mcp.server._get", new_callable=AsyncMock) as m:
        m.return_value = {"chunks": []}
        await fetch_file_chunks("acme", "repo", "src/x.py")
        m.assert_awaited_once_with(
            "/internal/chunks",
            {"org": "acme", "repo": "repo", "path": "src/x.py", "git_provider": "github"},
        )


@pytest.mark.asyncio
async def test_dependency_information() -> None:
    with patch("ssot_mcp.mcp.server._get", new_callable=AsyncMock) as m:
        m.return_value = {"deps": []}
        await dependency_information("acme", "  myrepo  ")
        m.assert_awaited_once_with(
            "/internal/dependencies",
            {"org": "acme", "repo": "myrepo", "git_provider": "github"},
        )


@pytest.mark.asyncio
async def test_org_repository_edges() -> None:
    with patch("ssot_mcp.mcp.server._get", new_callable=AsyncMock) as m:
        m.return_value = {"edges": []}
        await org_repository_edges("acme", "svc")
        m.assert_awaited_once_with(
            "/internal/cross-deps",
            {"org": "acme", "repo": "svc", "git_provider": "github"},
        )


@pytest.mark.asyncio
async def test_get_delegates_to_http() -> None:
    with patch("ssot_mcp.mcp.server._http", new_callable=AsyncMock) as m:
        m.return_value = {"ok": True}
        assert await _get("/x", {"a": 1}) == {"ok": True}
        m.assert_awaited_once_with("GET", "/x", params={"a": 1})


@pytest.mark.asyncio
async def test_post_delegates_to_http() -> None:
    with patch("ssot_mcp.mcp.server._http", new_callable=AsyncMock) as m:
        m.return_value = [1, 2]
        assert await _post("/search", {"q": "z"}) == [1, 2]
        m.assert_awaited_once_with("POST", "/search", json_body={"q": "z"}, timeout=120.0)


@pytest.fixture
async def isolated_http_client(monkeypatch: pytest.MonkeyPatch):
    """Reset module-level client; tests assign a MockTransport client. Restore prior client after."""
    import ssot_mcp.mcp.server as srv

    monkeypatch.setenv("SSOT_MCP_API_URL", "http://mcp-test.example")
    prev = srv._http_client
    srv._http_client = None
    yield srv
    if srv._http_client is not None and srv._http_client is not prev:
        await srv._http_client.aclose()
    srv._http_client = prev


@pytest.mark.asyncio
async def test_http_success_json(isolated_http_client) -> None:
    srv = isolated_http_client

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/organizations"
        return httpx.Response(200, json={"items": []})

    srv._http_client = httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
        base_url="http://mcp-test.example",
    )
    out = await srv._http("GET", "/organizations")
    assert out == {"items": []}


@pytest.mark.asyncio
async def test_http_non_json_body(isolated_http_client) -> None:
    srv = isolated_http_client

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"not json", headers={"content-type": "text/plain"})

    srv._http_client = httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
        base_url="http://mcp-test.example",
    )
    out = await srv._http("GET", "/x")
    assert out["error"] == "invalid_json"
    assert out["status"] == 200


@pytest.mark.asyncio
async def test_http_status_error(isolated_http_client) -> None:
    srv = isolated_http_client

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="upstream")

    srv._http_client = httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
        base_url="http://mcp-test.example",
    )
    out = await srv._http("GET", "/fail")
    assert out["error"] == "http"
    assert out["status"] == 503


@pytest.mark.asyncio
async def test_http_request_error(isolated_http_client) -> None:
    srv = isolated_http_client

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    srv._http_client = httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
        base_url="http://mcp-test.example",
    )
    out = await srv._http("GET", "/nope")
    assert out["error"] == "request"


@pytest.mark.asyncio
async def test_http_client_instance_lazy_init(isolated_http_client) -> None:
    srv = isolated_http_client
    assert srv._http_client is None
    c1 = await srv._http_client_instance()
    c2 = await srv._http_client_instance()
    assert c1 is c2
    await c1.aclose()
    srv._http_client = None


def test_main_invokes_run() -> None:
    with patch("ssot_mcp.mcp.server.mcp.run") as m:
        from ssot_mcp.mcp.server import main

        main()
        m.assert_called_once()


def test_mcp_has_instructions() -> None:
    from ssot_mcp.mcp.server import mcp

    assert mcp.instructions
    assert "lexical_search" in mcp.instructions

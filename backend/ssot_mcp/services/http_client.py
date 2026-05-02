"""Shared ``httpx.AsyncClient`` for outbound Git host / REST calls (connection reuse)."""

from __future__ import annotations

import httpx

_client: httpx.AsyncClient | None = None
_gitlab_insecure_client: httpx.AsyncClient | None = None


async def get_http_async_client() -> httpx.AsyncClient:
    """Return a process-wide async HTTP client (lazy-initialized, TLS verification on)."""
    global _client
    if _client is None:
        _client = httpx.AsyncClient(
            timeout=httpx.Timeout(60.0, connect=15.0),
            limits=httpx.Limits(max_keepalive_connections=20, max_connections=40),
            verify=True,
        )
    return _client


async def get_gitlab_http_async_client(*, tls_verify: bool) -> httpx.AsyncClient:
    """GitLab calls: shared verified client, or a separate singleton when TLS verify is disabled."""
    if tls_verify:
        return await get_http_async_client()
    global _gitlab_insecure_client
    if _gitlab_insecure_client is None:
        _gitlab_insecure_client = httpx.AsyncClient(
            timeout=httpx.Timeout(60.0, connect=15.0),
            limits=httpx.Limits(max_keepalive_connections=20, max_connections=40),
            verify=False,
        )
    return _gitlab_insecure_client


async def aclose_http_async_client() -> None:
    """Close shared clients (FastAPI lifespan / tests). Safe to call multiple times."""
    global _client, _gitlab_insecure_client
    if _client is not None:
        await _client.aclose()
        _client = None
    if _gitlab_insecure_client is not None:
        await _gitlab_insecure_client.aclose()
        _gitlab_insecure_client = None


def reset_http_async_client_for_tests() -> None:
    """Drop singletons without awaiting ``aclose`` (tests that monkeypatch client getters)."""
    global _client, _gitlab_insecure_client
    _client = None
    _gitlab_insecure_client = None

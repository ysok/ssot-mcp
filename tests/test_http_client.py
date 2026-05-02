from __future__ import annotations

import pytest

from ssot_mcp.services.http_client import (
    aclose_http_async_client,
    get_gitlab_http_async_client,
    get_http_async_client,
    reset_http_async_client_for_tests,
)


@pytest.mark.asyncio
async def test_get_http_async_client_singleton() -> None:
    reset_http_async_client_for_tests()
    c1 = await get_http_async_client()
    c2 = await get_http_async_client()
    assert c1 is c2
    await aclose_http_async_client()
    c3 = await get_http_async_client()
    assert c3 is not c1
    await aclose_http_async_client()
    reset_http_async_client_for_tests()


@pytest.mark.asyncio
async def test_gitlab_insecure_client_separate_singleton() -> None:
    reset_http_async_client_for_tests()
    secure = await get_gitlab_http_async_client(tls_verify=True)
    insecure = await get_gitlab_http_async_client(tls_verify=False)
    assert secure is not insecure
    insecure2 = await get_gitlab_http_async_client(tls_verify=False)
    assert insecure2 is insecure
    await aclose_http_async_client()
    reset_http_async_client_for_tests()

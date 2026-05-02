from __future__ import annotations

import os
from typing import Any
from urllib.parse import quote

from ssot_mcp.services.http_client import get_http_async_client
from ssot_mcp.services.http_link import link_header_next_url


def _github_headers(token: str | None = None) -> dict[str, str]:
    tok = (token or os.environ.get("GITHUB_TOKEN", "")).strip()
    headers: dict[str, str] = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if tok:
        headers["Authorization"] = f"Bearer {tok}"
    return headers


async def list_org_repos(org: str, token: str | None = None) -> list[str]:
    org = org.strip()
    if not org:
        return []
    headers = _github_headers(token)
    names: list[str] = []
    safe_org = quote(org, safe="")
    url: str | None = f"https://api.github.com/orgs/{safe_org}/repos?per_page=100&type=all"
    client = await get_http_async_client()
    while url:
        r = await client.get(url, headers=headers, timeout=60.0)
        r.raise_for_status()
        batch: list[dict[str, Any]] = r.json()
        for item in batch:
            if item.get("archived"):
                continue
            n = item.get("name")
            if isinstance(n, str):
                names.append(n)
        url = link_header_next_url(r.headers.get("Link", ""))
    return sorted(set(names))


async def fetch_github_repo(org: str, repo: str, token: str | None = None) -> dict[str, Any] | None:
    org, repo = org.strip(), repo.strip()
    headers = _github_headers(token)
    url = f"https://api.github.com/repos/{quote(org, safe='')}/{quote(repo, safe='')}"
    client = await get_http_async_client()
    r = await client.get(url, headers=headers, timeout=30.0)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    return r.json()

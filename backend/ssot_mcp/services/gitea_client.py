"""Gitea (and compatible) REST API for import flows."""

from __future__ import annotations

import os
from typing import Any
from urllib.parse import quote, urljoin, urlparse

from ssot_mcp.services.http_client import get_http_async_client


def gitea_api_root(base_url: str) -> str:
    b = (base_url or "").strip().rstrip("/")
    if not b:
        b = "https://codeberg.org"
    return b


def gitea_hostname(gitea_base_url: str) -> str:
    return (urlparse(gitea_base_url).hostname or "codeberg.org").lower().removeprefix("www.")


def _headers(token: str | None) -> dict[str, str]:
    tok = (token or os.environ.get("GITEA_TOKEN", "")).strip()
    h: dict[str, str] = {"Accept": "application/json"}
    if tok:
        h["Authorization"] = f"token {tok}"
    return h


async def verify_gitea_org_or_user(
    name: str,
    *,
    token: str | None = None,
    gitea_base_url: str = "https://codeberg.org",
) -> bool:
    n = name.strip()
    if not n:
        return False
    root = gitea_api_root(gitea_base_url)
    headers = _headers(token)
    client = await get_http_async_client()
    org_url = urljoin(root + "/", f"api/v1/orgs/{quote(n, safe='')}")
    r = await client.get(org_url, headers=headers, timeout=30.0)
    if r.status_code == 200:
        return True
    user_url = urljoin(root + "/", f"api/v1/users/{quote(n, safe='')}")
    r2 = await client.get(user_url, headers=headers, timeout=30.0)
    return r2.status_code == 200


async def list_org_or_user_repo_names(
    org_or_user: str,
    *,
    token: str | None = None,
    gitea_base_url: str = "https://codeberg.org",
) -> list[str]:
    """List repository **names** (slug) for a Gitea organization or user."""
    n = org_or_user.strip()
    if not n:
        return []
    root = gitea_api_root(gitea_base_url)
    headers = _headers(token)
    names: list[str] = []
    client = await get_http_async_client()

    async def collect(base_path: str) -> bool:
        """Return True if the org/user endpoint exists (at least one page returned 200)."""
        found = False
        for page in range(1, 500):
            url = urljoin(root + "/", f"{base_path}?limit=100&page={page}")
            r = await client.get(url, headers=headers, timeout=60.0)
            if r.status_code == 404 and page == 1:
                return False
            r.raise_for_status()
            batch: list[dict[str, Any]] = r.json()
            if not isinstance(batch, list):
                return found
            found = True
            for item in batch:
                if item.get("archived"):
                    continue
                nm = item.get("name")
                if isinstance(nm, str) and nm.strip():
                    names.append(nm.strip())
            if len(batch) < 100:
                break
        return found

    org_path = f"api/v1/orgs/{quote(n, safe='')}/repos"
    if await collect(org_path):
        return sorted(set(names))
    user_path = f"api/v1/users/{quote(n, safe='')}/repos"
    if await collect(user_path):
        return sorted(set(names))
    return sorted(set(names))


async def fetch_gitea_repo(
    owner: str,
    repo: str,
    *,
    token: str | None = None,
    gitea_base_url: str = "https://codeberg.org",
) -> dict[str, Any] | None:
    o, rname = owner.strip(), repo.strip()
    if not o or not rname:
        return None
    root = gitea_api_root(gitea_base_url)
    full_path = f"{o.strip().strip('/')}/{rname.strip()}"
    url = urljoin(root + "/", "api/v1/repos/" + quote(full_path, safe=""))
    headers = _headers(token)
    client = await get_http_async_client()
    r = await client.get(url, headers=headers, timeout=30.0)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    return r.json()

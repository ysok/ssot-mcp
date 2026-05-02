"""Bitbucket Cloud REST API (workspace repo listing) for import flows."""

from __future__ import annotations

import os
from typing import Any
from urllib.parse import quote

from ssot_mcp.services.http_client import get_http_async_client


def _auth(username: str | None, password: str | None) -> tuple[str, str] | None:
    u = (username or os.environ.get("BITBUCKET_USERNAME", "")).strip()
    p = (password or os.environ.get("BITBUCKET_TOKEN", "")).strip()
    if not u or not p:
        return None
    return (u, p)


async def verify_bitbucket_workspace(
    workspace: str,
    *,
    username: str | None = None,
    password: str | None = None,
) -> bool:
    ws = workspace.strip()
    if not ws:
        return False
    auth = _auth(username, password)
    if auth is None:
        return False
    url = f"https://api.bitbucket.org/2.0/workspaces/{quote(ws, safe='')}"
    client = await get_http_async_client()
    r = await client.get(url, auth=auth, timeout=30.0)
    if r.status_code == 404:
        return False
    r.raise_for_status()
    return True


async def list_workspace_repo_slugs(
    workspace: str,
    *,
    username: str | None = None,
    password: str | None = None,
) -> list[str]:
    ws = workspace.strip()
    if not ws:
        return []
    auth = _auth(username, password)
    if auth is None:
        raise ValueError(
            "Bitbucket import requires BITBUCKET_USERNAME and BITBUCKET_TOKEN (app password) in the environment",
        )
    names: list[str] = []
    url: str | None = f"https://api.bitbucket.org/2.0/repositories/{quote(ws, safe='')}?pagelen=100"
    client = await get_http_async_client()
    while url:
        r = await client.get(url, auth=auth, timeout=60.0)
        r.raise_for_status()
        data: dict[str, Any] = r.json()
        for item in data.get("values") or []:
            if item.get("parent"):
                continue
            if (item.get("scm") or "").lower() != "git":
                continue
            slug = item.get("slug")
            if isinstance(slug, str) and slug.strip():
                names.append(slug.strip())
        nxt = data.get("next")
        url = nxt.strip() if isinstance(nxt, str) and nxt.strip() else None
    return sorted(set(names))


async def fetch_bitbucket_repo(
    workspace: str,
    repo_slug: str,
    *,
    username: str | None = None,
    password: str | None = None,
) -> dict[str, Any] | None:
    ws, rs = workspace.strip(), repo_slug.strip()
    if not ws or not rs:
        return None
    auth = _auth(username, password)
    if auth is None:
        return None
    url = f"https://api.bitbucket.org/2.0/repositories/{quote(ws, safe='')}/{quote(rs, safe='')}"
    client = await get_http_async_client()
    r = await client.get(url, auth=auth, timeout=30.0)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    return r.json()

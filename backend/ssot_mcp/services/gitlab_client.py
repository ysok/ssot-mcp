"""GitLab REST API (project listing and metadata) for import flows."""

from __future__ import annotations

import os
import re
from typing import Any
from urllib.parse import quote, urljoin, urlparse, urlunparse

from ssot_mcp.config import get_settings
from ssot_mcp.services.http_client import get_gitlab_http_async_client
from ssot_mcp.services.http_link import link_header_next_url
from ssot_mcp.services.repo_urls import gitlab_group_api_id


def _gitlab_tls_verify() -> bool:
    """True unless settings disable TLS verification (self-signed GitLab)."""
    return bool(get_settings().gitlab_ssl_verify)


def _gitlab_api_root(base_url: str) -> str:
    b = (base_url or "").strip().rstrip("/")
    if not b:
        b = "https://gitlab.com"
    if b.lower().endswith("/api/v4"):
        return b
    return f"{b}/api/v4"


def gitlab_clone_web_origin(gitlab_base_url: str) -> str:
    """Origin (+ optional non-API path prefix) for ``git clone`` — never a trailing ``/api/v4`` REST path.

    Users often paste ``https://host/api/v4`` from API docs; Git HTTP lives at ``https://host/group/project.git``.
    """
    raw = (gitlab_base_url or "").strip()
    if not raw:
        return "https://gitlab.com"
    p = urlparse(raw)
    if p.scheme and p.netloc:
        path = (p.path or "").rstrip("/")
        path = re.sub(r"/api/v4$", "", path, flags=re.I)
        path = path.rstrip("/")
        out = urlunparse((p.scheme, p.netloc, path, "", "", "")).rstrip("/")
        return out or f"{p.scheme}://{p.netloc}"
    trimmed = re.sub(r"/api/v4/?$", "", raw, flags=re.I).rstrip("/")
    return trimmed or "https://gitlab.com"


def _headers(token: str | None) -> dict[str, str]:
    tok = (token or os.environ.get("GITLAB_TOKEN", "")).strip()
    h: dict[str, str] = {"Accept": "application/json"}
    if tok:
        h["PRIVATE-TOKEN"] = tok
    return h


async def list_group_project_names(
    group_path: str,
    *,
    token: str | None = None,
    gitlab_base_url: str = "https://gitlab.com",
) -> list[str]:
    """
    List non-archived project **names** (last path segment) directly under ``group_path``.

    Includes projects in subgroups when the GitLab API returns them (recursive listing).
    """
    gid = gitlab_group_api_id(group_path)
    root = _gitlab_api_root(gitlab_base_url)
    url: str | None = urljoin(root + "/", f"groups/{gid}/projects?per_page=100&include_subgroups=true")
    names: list[str] = []
    headers = _headers(token)
    verify = _gitlab_tls_verify()
    client = await get_gitlab_http_async_client(tls_verify=verify)
    while url:
        r = await client.get(url, headers=headers, timeout=60.0)
        r.raise_for_status()
        batch: list[dict[str, Any]] = r.json()
        for item in batch:
            if item.get("archived"):
                continue
            n = item.get("path") or item.get("name")
            if isinstance(n, str) and n.strip():
                names.append(n.strip())
        url = link_header_next_url(r.headers.get("Link", ""))
    return sorted(set(names))


async def fetch_gitlab_project(
    path_with_namespace: str,
    *,
    token: str | None = None,
    gitlab_base_url: str = "https://gitlab.com",
) -> dict[str, Any] | None:
    """GET /projects/:id — ``path_with_namespace`` is URL-encoded ``group%2Fproject``."""
    pid = quote(path_with_namespace.strip(), safe="")
    root = _gitlab_api_root(gitlab_base_url)
    url = urljoin(root + "/", f"projects/{pid}")
    client = await get_gitlab_http_async_client(tls_verify=_gitlab_tls_verify())
    r = await client.get(url, headers=_headers(token), timeout=30.0)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    return r.json()


async def verify_gitlab_group_exists(
    group_path: str,
    *,
    token: str | None = None,
    gitlab_base_url: str = "https://gitlab.com",
) -> bool:
    gid = gitlab_group_api_id(group_path)
    root = _gitlab_api_root(gitlab_base_url)
    url = urljoin(root + "/", f"groups/{gid}")
    client = await get_gitlab_http_async_client(tls_verify=_gitlab_tls_verify())
    r = await client.get(url, headers=_headers(token), timeout=30.0)
    if r.status_code == 404:
        return False
    r.raise_for_status()
    return True


def gitlab_hostname(gitlab_base_url: str) -> str:
    return (urlparse(gitlab_base_url).hostname or "gitlab.com").lower().removeprefix("www.")

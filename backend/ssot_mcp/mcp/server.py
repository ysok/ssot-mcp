"""MCP server — tools proxy to ``SSOT_MCP_API_URL`` (stdio default; optional HTTP on ``/v1/mcp``)."""

from __future__ import annotations

import os
from typing import Any, Literal
from urllib.parse import quote

import httpx
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

_MCP_INSTRUCTIONS = """\
SSOT MCP: query indexed GitHub orgs/repos and search code. Use list_organizations / list_repositories
to discover scope. Prefer lexical_search for exact symbols or paths; semantic_search for conceptual questions.
repository_metadata gives workflow state. fetch_file_chunks returns stored chunks for a file path; use
dependency_information and org_repository_edges for manifests and cross-repo links."""

# FastMCP defaults host=127.0.0.1, which turns on DNS rebinding protection with localhost-only
# allowed_hosts. Streamable HTTP is mounted on the API; Cursor uses LAN hostnames/IPs in Host
# (e.g. 192.168.0.20:8000) — that must be accepted. Protection is off here; restrict /v1/mcp at the network layer.
mcp = FastMCP(
    "ssot-mcp",
    instructions=_MCP_INSTRUCTIONS,
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
)

# One shared AsyncClient for all MCP sessions in this process (stdio or concurrent streamable HTTP).
# Per-session FastMCP lifespan would race on a global client; lazy init keeps one pool safely shared.
_http_client: httpx.AsyncClient | None = None


def _api() -> str:
    return os.environ.get("SSOT_MCP_API_URL", "http://127.0.0.1:8000").rstrip("/")


def _repo_path_segment(repo: str) -> str:
    """URL path segment for `{repo}` in `/repositories/{repo}/…`."""
    s = repo.strip()
    if not s:
        raise ValueError("repo must be non-empty")
    return quote(s, safe="")


def _repositories_query_params(
    org: str | None, page: int, page_size: int, *, git_provider: str = "github"
) -> dict[str, Any]:
    params: dict[str, Any] = {"page": max(1, page), "page_size": min(max(1, page_size), 50)}
    o = (org or "").strip()
    if o:
        params["org"] = o
        params["git_provider"] = (git_provider or "github").strip().lower() or "github"
    return params


def _mcp_http_default_headers() -> dict[str, str]:
    h: dict[str, str] = {"User-Agent": "ssot-mcp-mcp/0.1"}
    secret = (os.environ.get("SSOT_MCP_SECRET") or "").strip()
    if secret:
        h["Authorization"] = f"Bearer {secret}"
    return h


async def _http_client_instance() -> httpx.AsyncClient:
    global _http_client
    if _http_client is None:
        _http_client = httpx.AsyncClient(
            timeout=httpx.Timeout(120.0, connect=15.0),
            limits=httpx.Limits(max_keepalive_connections=8, max_connections=16),
            headers=_mcp_http_default_headers(),
        )
    return _http_client


async def _http(
    method: Literal["GET", "POST"],
    path: str,
    *,
    params: dict[str, Any] | None = None,
    json_body: dict[str, Any] | None = None,
    timeout: float = 60.0,
) -> Any:
    url = f"{_api()}{path}"
    client = await _http_client_instance()
    try:
        r = await client.request(
            method,
            url,
            params=params or None,
            json=json_body,
            timeout=timeout,
        )
        r.raise_for_status()
        try:
            return r.json()
        except ValueError:
            return {
                "error": "invalid_json",
                "status": r.status_code,
                "detail": (r.text or "")[:2000],
            }
    except httpx.HTTPStatusError as e:
        return {"error": "http", "status": e.response.status_code, "detail": (e.response.text or "")[:2000]}
    except httpx.RequestError as e:
        return {"error": "request", "detail": str(e)[:2000]}


async def _get(path: str, params: dict[str, Any] | None = None) -> Any:
    return await _http("GET", path, params=params)


async def _post(path: str, json_body: dict[str, Any] | None = None, *, timeout: float = 120.0) -> Any:
    return await _http("POST", path, json_body=json_body, timeout=timeout)


@mcp.tool()
async def list_organizations() -> dict[str, Any]:
    """List GitHub organizations present in the ssot-mcp database."""
    return await _get("/organizations")


@mcp.tool()
async def list_repositories(
    org: str | None = None,
    page: int = 1,
    page_size: int = 50,
    git_provider: str = "github",
) -> dict[str, Any]:
    """List repositories: paginated across all orgs if `org` is omitted; otherwise filter by one org (GitHub slug/URL or GitLab group path)."""
    return await _get("/repositories", _repositories_query_params(org, page, page_size, git_provider=git_provider))


@mcp.tool()
async def repository_metadata(org: str, repo: str, git_provider: str = "github") -> dict[str, Any]:
    """Return workflow status, current step, and last error for one repository."""
    seg = _repo_path_segment(repo)
    return await _get(f"/repositories/{seg}", {"org": org, "git_provider": git_provider})


@mcp.tool()
async def lexical_search(
    org: str, query: str, repo: str | None = None, git_provider: str = "github"
) -> list[dict[str, Any]] | dict[str, Any]:
    """Zoekt-backed exact / file / symbol style search."""
    body: dict[str, Any] = {
        "query": query,
        "mode": "lexical",
        "org": org,
        "scope": "org",
        "git_provider": git_provider,
    }
    if repo:
        body["scope"] = "repo"
        body["repo"] = repo
    return await _post("/search", body)


@mcp.tool()
async def semantic_search(
    org: str, query: str, repo: str | None = None, git_provider: str = "github"
) -> list[dict[str, Any]] | dict[str, Any]:
    """Natural-language code search via Chroma embeddings."""
    body: dict[str, Any] = {
        "query": query,
        "mode": "semantic",
        "org": org,
        "scope": "org",
        "git_provider": git_provider,
    }
    if repo:
        body["scope"] = "repo"
        body["repo"] = repo
    return await _post("/search", body)


@mcp.tool()
async def fetch_file_chunks(
    org: str, repo: str, relative_path: str, git_provider: str = "github"
) -> dict[str, Any]:
    """Return stored semantic chunks for a file (relative path within the repo)."""
    return await _get(
        "/internal/chunks",
        {"org": org, "repo": repo.strip(), "path": relative_path, "git_provider": git_provider},
    )


@mcp.tool()
async def dependency_information(org: str, repo: str, git_provider: str = "github") -> dict[str, Any]:
    """Summarize dependency manifests (package.json, pyproject.toml, requirements.txt, etc.)."""
    return await _get(
        "/internal/dependencies",
        {"org": org, "repo": repo.strip(), "git_provider": git_provider},
    )


@mcp.tool()
async def org_repository_edges(org: str, repo: str, git_provider: str = "github") -> dict[str, Any]:
    """First-party edges from this repo to sibling repos under the same org (manifest / URL scan)."""
    return await _get(
        "/internal/cross-deps",
        {"org": org, "repo": repo.strip(), "git_provider": git_provider},
    )


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()

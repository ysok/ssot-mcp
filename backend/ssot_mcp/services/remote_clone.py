"""Build authenticated HTTPS clone URLs for supported Git providers."""

from __future__ import annotations

from urllib.parse import quote, urlparse, urlunparse

from ssot_mcp.config import get_settings
from ssot_mcp.services.git_providers import custom_git_clone_base, normalize_provider
from ssot_mcp.services.gitlab_client import gitlab_clone_web_origin


def https_clone_url(
    *,
    git_provider: str,
    org: str,
    repo: str,
    github_token: str = "",
    gitlab_token: str = "",
    gitlab_base_url: str = "https://gitlab.com",
    bitbucket_username: str = "",
    bitbucket_token: str = "",
    gitea_token: str = "",
    gitea_base_url: str = "https://codeberg.org",
) -> str:
    """
    Return an ``https://`` clone URL, embedding the token when required by the host.

    GitLab uses ``oauth2`` as the HTTP user for personal / OAuth tokens over HTTPS.
    Custom providers (``SSOT_MCP_CUSTOM_GIT_SOURCES``) use ``{base}/{org}/{repo}.git`` and optional
    ``SSOT_MCP_CUSTOM_GIT_TOKEN`` (GitHub-style ``token@host``).
    """
    p = normalize_provider(git_provider)
    if p == "github":
        tok = (github_token or "").strip()
        path = f"github.com/{quote(org, safe='/')}/{quote(repo, safe='/')}.git"
        if tok:
            return f"https://{quote(tok, safe='')}@{path}"
        return f"https://{path}"

    if p == "gitlab":
        tok = (gitlab_token or "").strip()
        parsed = urlparse(gitlab_clone_web_origin(gitlab_base_url or "https://gitlab.com").strip())
        host = (parsed.hostname or "gitlab.com").lower().removeprefix("www.")
        root_path = (parsed.path or "").strip("/")
        segments = [x for x in (root_path, org.strip("/"), repo.strip()) if x]
        body = "/".join(segments)
        path = f"{host}/{body}.git"
        if tok:
            return f"https://oauth2:{quote(tok, safe='')}@{path}"
        return f"https://{path}"

    if p == "bitbucket":
        u = (bitbucket_username or "").strip()
        tok = (bitbucket_token or "").strip()
        path = f"bitbucket.org/{quote(org, safe='/')}/{quote(repo, safe='/')}.git"
        if u and tok:
            return f"https://{quote(u, safe='')}:{quote(tok, safe='')}@{path}"
        return f"https://{path}"

    if p == "gitea":
        tok = (gitea_token or "").strip()
        root = (gitea_base_url or "https://codeberg.org").strip().rstrip("/")
        parsed = urlparse(root)
        host = (parsed.hostname or "codeberg.org").lower().removeprefix("www.")
        root_path = (parsed.path or "").strip("/")
        tail = f"{quote(org.strip('/'), safe='/')}/{quote(repo.strip(), safe='/')}.git"
        segments = [x for x in (root_path, tail) if x]
        body = "/".join(segments)
        path = f"{host}/{body}"
        if tok:
            return f"https://{quote(tok, safe='')}@{path}"
        return f"https://{path}"

    base = custom_git_clone_base(p)
    if not base:
        raise ValueError(
            f"git_provider {p!r} has no clone base URL; set SSOT_MCP_CUSTOM_GIT_SOURCES "
            f"with an entry like {p!r}|https://your-git-host",
        )
    tail = f"{quote(org.strip('/'), safe='/')}/{quote(repo.strip(), safe='/')}.git"
    full = base.rstrip("/") + "/" + tail
    custom_tok = (get_settings().ssot_mcp_custom_git_token or "").strip() or (github_token or "").strip()
    if custom_tok:
        parsed = urlparse(full)
        netloc = f"{quote(custom_tok, safe='')}@{parsed.netloc}"
        return urlunparse((parsed.scheme, netloc, parsed.path, "", "", ""))
    return full

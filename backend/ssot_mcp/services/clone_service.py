"""Clone or pull a remote Git repository (GitHub, GitLab, or ``SSOT_MCP_CUSTOM_GIT_SOURCES`` hosts)."""

from __future__ import annotations

import os
from contextlib import nullcontext

from git import Repo

from ssot_mcp.config import get_settings
from ssot_mcp.paths import repo_source_dir
from ssot_mcp.services.git_providers import normalize_provider
from ssot_mcp.services.remote_clone import https_clone_url


def _git_pack_threads() -> str:
    """Single-threaded pack by default avoids EAGAIN under tight cgroup pids with many concurrent clones."""
    raw = (os.environ.get("SSOT_MCP_GIT_PACK_THREADS") or "1").strip()
    return raw if raw.isdigit() and int(raw) >= 1 else "1"


def _configure_git_pack_threads(repo: Repo) -> None:
    n = _git_pack_threads()
    with repo.config_writer() as cw:
        cw.set_value("pack", "threads", n)


def _clone_targets(org: str, repo: str, source_org: str | None, source_repo: str | None) -> tuple[str, str]:
    o, r = org, repo
    if source_org:
        o = source_org
    if source_repo:
        r = source_repo
    return o, r


def clone_or_pull(
    org: str,
    repo: str,
    *,
    git_provider: str = "github",
    github_token: str | None = None,
    gitlab_token: str | None = None,
    gitlab_base_url: str = "https://gitlab.com",
    source_org: str | None = None,
    source_repo: str | None = None,
) -> str:
    gp = normalize_provider(git_provider)
    dest = repo_source_dir(org, repo, git_provider=gp)
    dest.parent.mkdir(parents=True, exist_ok=True)
    s = get_settings()
    gh_tok = (github_token if github_token is not None else os.environ.get("GITHUB_TOKEN", "")).strip()
    gl_tok = (gitlab_token if gitlab_token is not None else os.environ.get("GITLAB_TOKEN", "")).strip()
    if not gh_tok:
        gh_tok = (s.github_token or "").strip()
    if not gl_tok:
        gl_tok = (s.gitlab_token or "").strip()
    co, cr = _clone_targets(org, repo, source_org, source_repo)
    gl_base = (gitlab_base_url or s.gitlab_base_url or "https://gitlab.com").strip()
    # Existing working tree: pull only (uses ``origin`` from the clone). Avoids requiring
    # ``SSOT_MCP_CUSTOM_GIT_SOURCES`` when repos were materialized manually or via Scan import.
    if (dest / ".git").exists():
        r = Repo(dest)
        _configure_git_pack_threads(r)
        pull_ctx = (
            r.git.custom_environment(GIT_SSL_NO_VERIFY="1")
            if gp == "gitlab" and not s.gitlab_ssl_verify
            else nullcontext()
        )
        with pull_ctx:
            r.remotes.origin.pull()
        return str(dest)
    url = https_clone_url(
        git_provider=gp,
        org=co,
        repo=cr,
        github_token=gh_tok,
        gitlab_token=gl_tok,
        gitlab_base_url=gl_base,
        bitbucket_username=s.bitbucket_username,
        bitbucket_token=s.bitbucket_token,
        gitea_token=s.gitea_token,
        gitea_base_url=s.gitea_base_url,
    )
    n = _git_pack_threads()
    clone_env = os.environ.copy()
    if gp == "gitlab" and not s.gitlab_ssl_verify:
        clone_env["GIT_SSL_NO_VERIFY"] = "1"
    Repo.clone_from(
        url,
        dest,
        depth=1,
        multi_options=["-c", f"pack.threads={n}"],
        allow_unsafe_options=True,
        env=clone_env,
    )
    _configure_git_pack_threads(Repo(dest))
    return str(dest)

"""
Parse repository and organization URLs for GitHub, GitLab, Bitbucket Cloud, and Gitea-compatible hosts.

Designed so additional providers can register hostnames and URL shapes later
without rewriting call sites that consume :class:`ParsedRepoRef`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import quote, urljoin, urlparse

from ssot_mcp.services import github_org_slug as gh
from ssot_mcp.services.git_providers import custom_git_clone_base, normalize_provider

_GITLAB_SSH = re.compile(
    r"^git@(?P<host>[^:\s]+):(?P<path>[^\s]+\.git)\s*$",
    re.IGNORECASE,
)
_GITHUB_SSH = re.compile(
    r"^git@github\.com:(?P<path>[^\s]+\.git)\s*$",
    re.IGNORECASE,
)
_BITBUCKET_SSH = re.compile(
    r"^git@bitbucket\.org:(?P<path>[^\s]+\.git)\s*$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ParsedRepoRef:
    """Resolved owner/group + repository name for a supported host."""

    git_provider: str
    org: str
    repo: str
    host: str


def _gitlab_host_from_netloc(hostname: str, configured_base_host: str) -> str | None:
    h = (hostname or "").lower().removeprefix("www.")
    cfg = (configured_base_host or "").lower().removeprefix("www.")
    if not h:
        return None
    if cfg and h == cfg:
        return hostname
    if h == "gitlab.com" or h.endswith(".gitlab.com"):
        return hostname
    # Self-managed GitLab (e.g. gitlab.example.com, git.gitlab.example.org)
    if h.startswith("gitlab.") or ".gitlab." in h:
        return hostname
    return None


def _bitbucket_host_from_netloc(hostname: str) -> str | None:
    h = (hostname or "").lower().removeprefix("www.")
    if h == "bitbucket.org":
        return hostname
    return None


def _gitea_host_from_netloc(hostname: str, configured_base_host: str) -> str | None:
    h = (hostname or "").lower().removeprefix("www.")
    cfg = (configured_base_host or "").lower().removeprefix("www.")
    if not h:
        return None
    if cfg and h == cfg:
        return hostname
    if h in ("codeberg.org", "gitea.com", "try.gitea.io", "notabug.org"):
        return hostname
    if h.endswith(".codeberg.org"):
        return hostname
    if h.startswith("gitea.") or ".gitea." in h:
        return hostname
    return None


def _parsed_repo_bitbucket_https(parsed) -> ParsedRepoRef:
    host = (parsed.hostname or "").lower().removeprefix("www.")
    if host != "bitbucket.org":
        raise ValueError("Bitbucket import expects bitbucket.org")
    parts = [p.removesuffix(".git") for p in (parsed.path or "").split("/") if p]
    if len(parts) < 2:
        raise ValueError(
            "Bitbucket repository URL must include workspace and repo, e.g. https://bitbucket.org/acme/widget"
        )
    return ParsedRepoRef(git_provider="bitbucket", org=parts[0], repo=parts[1], host="bitbucket.org")


def _parsed_repo_gitea_https(parsed, *, gitea_api_host: str) -> ParsedRepoRef:
    host = (parsed.hostname or "").lower().removeprefix("www.")
    if not _gitea_host_from_netloc(host, gitea_api_host):
        raise ValueError("Gitea import URL host is not allowed for this server configuration")
    parts = [p.removesuffix(".git") for p in (parsed.path or "").split("/") if p]
    if len(parts) < 2:
        raise ValueError(
            "Gitea repository URL must include owner and repo, e.g. https://codeberg.org/forgejo/forgejo"
        )
    repo = parts[-1]
    org = "/".join(parts[:-1])
    if not org or not repo:
        raise ValueError("invalid Gitea repository path")
    return ParsedRepoRef(git_provider="gitea", org=org, repo=repo, host=host)


def _parse_remote_repo_ref_github_only(raw: str) -> ParsedRepoRef:
    s = raw.strip()
    m = _GITHUB_SSH.match(s)
    if m:
        path = m.group("path").strip().removesuffix(".git")
        bits = [b for b in path.split("/") if b]
        if len(bits) != 2:
            raise ValueError("GitHub SSH URL must look like git@github.com:owner/repo.git")
        o, r = gh.parse_github_repo_url(f"https://github.com/{bits[0]}/{bits[1]}")
        if o == gh.FALLBACK_REPO_ORG:
            raise ValueError("could not parse GitHub owner and repository from SSH URL")
        return ParsedRepoRef(git_provider="github", org=o, repo=r, host="github.com")

    low = s.lower()
    if not low.startswith(("http://", "https://")):
        parts = [p.strip() for p in s.split("/") if p.strip()]
        if len(parts) == 2:
            o, r = gh.parse_github_repo_url(f"https://github.com/{parts[0]}/{parts[1]}")
            if o == gh.FALLBACK_REPO_ORG:
                raise ValueError("could not parse GitHub owner and repository")
            return ParsedRepoRef(git_provider="github", org=o, repo=r, host="github.com")
        raise ValueError("GitHub import expects github.com URL, git@github.com:owner/repo.git, or owner/repo")

    parsed = urlparse(s)
    host = (parsed.hostname or "").lower().removeprefix("www.")
    if host != "github.com":
        raise ValueError("GitHub was selected but the URL is not on github.com")
    o, r = gh.parse_github_repo_url(s)
    if o == gh.FALLBACK_REPO_ORG:
        raise ValueError("could not parse GitHub owner and repository from URL")
    return ParsedRepoRef(git_provider="github", org=o, repo=r, host="github.com")


def _parse_remote_repo_ref_gitlab_only(raw: str, *, gitlab_api_host: str) -> ParsedRepoRef:
    s = raw.strip()
    low = s.lower()
    if "github.com" in low and ("http://" in low or "https://" in low or low.startswith("git@github.com")):
        raise ValueError("GitLab was selected but the URL points to github.com")

    if not s.startswith(("http://", "https://", "git@")):
        raise ValueError("GitLab import requires a full https:// or git@… repository URL")

    if s.startswith(("http://", "https://")):
        parsed = urlparse(s)
    else:
        parsed = urlparse(f"https://{s}")
    host = (parsed.hostname or "").lower().removeprefix("www.")
    if host == "github.com":
        raise ValueError("GitLab was selected but the URL points to github.com")
    if host == "bitbucket.org":
        raise ValueError("GitLab was selected but the URL points to bitbucket.org")
    if _gitea_host_from_netloc(host, "codeberg.org"):
        raise ValueError("GitLab was selected but the host looks like Gitea — pick Gitea as the provider")

    gl_host = _gitlab_host_from_netloc(host, gitlab_api_host)
    if gl_host:
        path_parts = [p for p in (parsed.path or "").split("/") if p]
        path_parts = [p.removesuffix(".git") for p in path_parts]
        if len(path_parts) < 2:
            raise ValueError(
                "GitLab repository URL must include a namespace and project, e.g. https://gitlab.com/group/project"
            )
        repo = path_parts[-1]
        org = "/".join(path_parts[:-1])
        if not org or not repo:
            raise ValueError("invalid GitLab repository path")
        return ParsedRepoRef(git_provider="gitlab", org=org, repo=repo, host=gl_host)

    m = _GITLAB_SSH.match(s)
    if m:
        gl_host = _gitlab_host_from_netloc(m.group("host").lower().removeprefix("www."), gitlab_api_host)
        if gl_host:
            path = m.group("path").strip().removesuffix(".git")
            bits = [b for b in path.split("/") if b]
            if len(bits) < 2:
                raise ValueError("GitLab SSH URL must look like git@host:group/project.git")
            return ParsedRepoRef(
                git_provider="gitlab",
                org="/".join(bits[:-1]),
                repo=bits[-1],
                host=m.group("host"),
            )

    raise ValueError("unsupported git host in URL for GitLab import (supported: known GitLab hosts)")


def _parse_remote_repo_ref_bitbucket_only(raw: str) -> ParsedRepoRef:
    s = raw.strip()
    low = s.lower()
    if "github.com" in low and "bitbucket.org" not in low:
        raise ValueError("Bitbucket was selected but the URL points to github.com")
    if not s.startswith(("http://", "https://", "git@")):
        raise ValueError("Bitbucket import requires a full https://bitbucket.org/… or git@bitbucket.org:… URL")
    if s.startswith(("http://", "https://")):
        return _parsed_repo_bitbucket_https(urlparse(s))
    m = _BITBUCKET_SSH.match(s)
    if m:
        path = m.group("path").strip().removesuffix(".git")
        bits = [b for b in path.split("/") if b]
        if len(bits) != 2:
            raise ValueError("Bitbucket SSH URL must look like git@bitbucket.org:workspace/repo.git")
        return ParsedRepoRef(git_provider="bitbucket", org=bits[0], repo=bits[1], host="bitbucket.org")
    raise ValueError("Bitbucket import expects bitbucket.org URLs only")


def _parse_remote_repo_ref_gitea_only(raw: str, *, gitea_api_host: str) -> ParsedRepoRef:
    s = raw.strip()
    low = s.lower()
    if "github.com" in low and ("http://" in low or "https://" in low):
        raise ValueError("Gitea was selected but the URL points to github.com")
    if not s.startswith(("http://", "https://", "git@")):
        raise ValueError("Gitea import requires a full https:// or git@… repository URL")
    if s.startswith(("http://", "https://")):
        parsed = urlparse(s)
        host = (parsed.hostname or "").lower().removeprefix("www.")
        if not _gitea_host_from_netloc(host, gitea_api_host):
            raise ValueError("Gitea was selected but the URL host is not allowed for this server configuration")
        return _parsed_repo_gitea_https(parsed, gitea_api_host=gitea_api_host)
    m = _GITLAB_SSH.match(s)
    if not m:
        raise ValueError("expected git@host:owner/repo.git for Gitea SSH")
    ssh_host = m.group("host").lower().removeprefix("www.")
    if not _gitea_host_from_netloc(ssh_host, gitea_api_host):
        raise ValueError("Gitea SSH host is not allowed for this server configuration")
    path = m.group("path").strip().removesuffix(".git")
    bits = [b for b in path.split("/") if b]
    if len(bits) < 2:
        raise ValueError("Gitea SSH URL must look like git@host:owner/repo.git")
    return ParsedRepoRef(
        git_provider="gitea",
        org="/".join(bits[:-1]),
        repo=bits[-1],
        host=m.group("host"),
    )


def _parse_remote_repo_ref_auto(raw: str, *, gitlab_api_host: str, gitea_api_host: str) -> ParsedRepoRef:
    s = raw.strip()
    low = s.lower()
    if (
        "github.com" not in low
        and "gitlab" not in low
        and "bitbucket.org" not in low
        and not low.startswith(("http://", "https://"))
    ):
        parts = [p.strip() for p in s.split("/") if p.strip()]
        if len(parts) == 2:
            o, r = gh.parse_github_repo_url(f"https://github.com/{parts[0]}/{parts[1]}")
            if o == gh.FALLBACK_REPO_ORG:
                raise ValueError("could not parse GitHub owner and repository")
            return ParsedRepoRef(git_provider="github", org=o, repo=r, host="github.com")
        raise ValueError(
            "expected owner/repo shorthand for GitHub, or a full https URL for GitLab, Bitbucket, or Gitea"
        )

    if s.startswith(("http://", "https://")):
        parsed = urlparse(s)
    else:
        parsed = urlparse(f"https://{s}")
    host = (parsed.hostname or "").lower().removeprefix("www.")
    if host == "github.com":
        o, r = gh.parse_github_repo_url(s)
        if o == gh.FALLBACK_REPO_ORG:
            raise ValueError("could not parse GitHub owner and repository from URL")
        return ParsedRepoRef(git_provider="github", org=o, repo=r, host="github.com")

    if host == "bitbucket.org" and s.startswith(("http://", "https://")):
        return _parsed_repo_bitbucket_https(parsed)

    if s.startswith(("http://", "https://")) and _gitea_host_from_netloc(host, gitea_api_host):
        return _parsed_repo_gitea_https(parsed, gitea_api_host=gitea_api_host)

    gl_host = _gitlab_host_from_netloc(host, gitlab_api_host)
    if gl_host:
        path_parts = [p for p in (parsed.path or "").split("/") if p]
        path_parts = [p.removesuffix(".git") for p in path_parts]
        if len(path_parts) < 2:
            raise ValueError("GitLab repository URL must include a namespace and project, e.g. https://gitlab.com/group/project")
        repo = path_parts[-1]
        org = "/".join(path_parts[:-1])
        if not org or not repo:
            raise ValueError("invalid GitLab repository path")
        return ParsedRepoRef(git_provider="gitlab", org=org, repo=repo, host=gl_host)

    m = _GITLAB_SSH.match(s)
    if m:
        ssh_host = m.group("host").lower().removeprefix("www.")
        gl_host = _gitlab_host_from_netloc(ssh_host, gitlab_api_host)
        if gl_host:
            path = m.group("path").strip().removesuffix(".git")
            bits = [b for b in path.split("/") if b]
            if len(bits) < 2:
                raise ValueError("GitLab SSH URL must look like git@host:group/project.git")
            return ParsedRepoRef(
                git_provider="gitlab",
                org="/".join(bits[:-1]),
                repo=bits[-1],
                host=m.group("host"),
            )
        if _gitea_host_from_netloc(ssh_host, gitea_api_host):
            path = m.group("path").strip().removesuffix(".git")
            bits = [b for b in path.split("/") if b]
            if len(bits) < 2:
                raise ValueError("Gitea SSH URL must look like git@host:owner/repo.git")
            return ParsedRepoRef(
                git_provider="gitea",
                org="/".join(bits[:-1]),
                repo=bits[-1],
                host=m.group("host"),
            )

    bb = _BITBUCKET_SSH.match(s)
    if bb:
        path = bb.group("path").strip().removesuffix(".git")
        bits = [b for b in path.split("/") if b]
        if len(bits) == 2:
            return ParsedRepoRef(git_provider="bitbucket", org=bits[0], repo=bits[1], host="bitbucket.org")

    raise ValueError("unsupported git host in URL (supported: github.com, GitLab, bitbucket.org, Gitea)")


def parse_remote_repo_ref(
    raw: str,
    *,
    gitlab_api_host: str = "gitlab.com",
    gitea_api_host: str = "codeberg.org",
    force_git_provider: str | None = None,
) -> ParsedRepoRef:
    """
    Parse a Git host repository URL, SSH remote, or ``owner/repo`` shorthand (GitHub only).

    When ``force_git_provider`` is set, parsing follows that provider only.

    Raises ``ValueError`` when the URL is empty or not a supported host.
    """
    s = raw.strip()
    if not s:
        raise ValueError("URL is empty")
    fp = (force_git_provider or "").strip().lower()
    if fp in ("github", "gh"):
        return _parse_remote_repo_ref_github_only(s)
    if fp in ("gitlab", "gl"):
        return _parse_remote_repo_ref_gitlab_only(s, gitlab_api_host=gitlab_api_host)
    if fp in ("bitbucket", "bb"):
        return _parse_remote_repo_ref_bitbucket_only(s)
    if fp == "gitea":
        return _parse_remote_repo_ref_gitea_only(s, gitea_api_host=gitea_api_host)
    if fp:
        raise ValueError("unsupported force_git_provider for repository URL import")
    return _parse_remote_repo_ref_auto(s, gitlab_api_host=gitlab_api_host, gitea_api_host=gitea_api_host)


def normalize_gitlab_group_import_path(raw: str, *, gitlab_api_host: str = "gitlab.com") -> str:
    """
    Normalize a pasted GitLab **group** URL or path for ``import-org`` (list projects in group).

    Accepts ``https://gitlab.com/my/deep/group``, ``gitlab.com/my/group``, or ``my/group``.
    """
    s0 = raw.strip()
    if not s0:
        raise ValueError("GitLab group is empty")
    low = s0.lower()
    if low.startswith(("http://", "https://")):
        parsed = urlparse(s0)
        host = (parsed.hostname or "").lower().removeprefix("www.")
        if not _gitlab_host_from_netloc(host, gitlab_api_host):
            raise ValueError("URL must point to your GitLab instance")
        parts = [p.removesuffix(".git") for p in (parsed.path or "").split("/") if p]
        if not parts:
            raise ValueError("GitLab URL must include the group path, e.g. https://gitlab.com/acme/team")
        return _validate_gitlab_path("/".join(parts))
    if "gitlab.com/" in low:
        url = s0 if low.startswith("http") else f"https://{s0}"
        return normalize_gitlab_group_import_path(url, gitlab_api_host=gitlab_api_host)
    if "/" in s0 and not s0.startswith("git@"):
        return _validate_gitlab_path(s0)
    parsed = urlparse(f"https://{s0}")
    host = (parsed.hostname or "").lower().removeprefix("www.")
    if not _gitlab_host_from_netloc(host, gitlab_api_host):
        raise ValueError("expected a GitLab group URL such as https://gitlab.com/acme/subgroup")
    parts = [p.removesuffix(".git") for p in (parsed.path or "").split("/") if p]
    if not parts:
        raise ValueError("GitLab URL must include the group path")
    return _validate_gitlab_path("/".join(parts))


def normalize_bitbucket_workspace_import_path(raw: str) -> str:
    """Normalize a Bitbucket Cloud **workspace** URL or slug for ``import-org``."""
    s0 = raw.strip()
    if not s0:
        raise ValueError("Bitbucket workspace is empty")
    low = s0.lower()
    if low.startswith(("http://", "https://")):
        parsed = urlparse(s0)
        if (parsed.hostname or "").lower().removeprefix("www.") != "bitbucket.org":
            raise ValueError("URL must point to bitbucket.org")
        parts = [p.removesuffix(".git") for p in (parsed.path or "").split("/") if p]
        if not parts:
            raise ValueError("Bitbucket URL must include the workspace, e.g. https://bitbucket.org/acme")
        return gh.normalize_github_org_slug(parts[0])
    if "bitbucket.org/" in low:
        url = s0 if low.startswith("http") else f"https://{s0}"
        return normalize_bitbucket_workspace_import_path(url)
    if "/" in s0:
        raise ValueError("Bitbucket workspace import expects a single workspace slug or a bitbucket.org URL")
    return gh.normalize_github_org_slug(s0)


def normalize_gitea_group_import_path(raw: str, *, gitea_api_host: str = "codeberg.org") -> str:
    """Normalize a Gitea **user or organization** path for ``import-org`` (same segment rules as GitLab paths)."""
    s0 = raw.strip()
    if not s0:
        raise ValueError("Gitea owner path is empty")
    low = s0.lower()
    if low.startswith(("http://", "https://")):
        parsed = urlparse(s0)
        h = (parsed.hostname or "").lower().removeprefix("www.")
        if not _gitea_host_from_netloc(h, gitea_api_host):
            raise ValueError("URL must point to your configured Gitea instance or a supported public host")
        parts = [p.removesuffix(".git") for p in (parsed.path or "").split("/") if p]
        if not parts:
            raise ValueError("Gitea URL must include the owner or organization path")
        return _validate_gitlab_path("/".join(parts))
    return _validate_gitlab_path(s0)


_GITLAB_SEGMENT = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,254}$")


def validate_gitlab_org_key(raw: str) -> str:
    """Validate a GitLab namespace path used as ``org`` in the DB (``group`` or ``parent/child``)."""
    return _validate_gitlab_path(raw)


def _validate_gitlab_path(path: str) -> str:
    segments = [p for p in path.strip().strip("/").split("/") if p]
    if not segments:
        raise ValueError("GitLab path is empty")
    if len("/".join(segments)) > 256:
        raise ValueError("GitLab path is too long")
    for seg in segments:
        if not _GITLAB_SEGMENT.match(seg):
            raise ValueError(f"invalid GitLab path segment: {seg}")
    return "/".join(segments)


def _normalize_import_org_github_only(raw: str) -> tuple[str, str]:
    s = raw.strip()
    low = s.lower()
    if low.startswith(("http://", "https://")):
        h = (urlparse(s).hostname or "").lower().removeprefix("www.")
        if h != "github.com":
            raise ValueError("GitHub was selected but the URL is not on github.com")
        return "github", gh.normalize_github_org_slug(s)
    if "/" in s:
        raise ValueError(
            "GitHub organization import expects a single org slug or a https://github.com/org URL, not a path with slashes"
        )
    return "github", gh.normalize_github_org_slug(s)


def _normalize_import_org_gitlab_only(raw: str, *, gitlab_api_host: str) -> tuple[str, str]:
    s = raw.strip()
    low = s.lower()
    if low.startswith(("http://", "https://")):
        parsed = urlparse(s)
        h = (parsed.hostname or "").lower().removeprefix("www.")
        if h == "github.com":
            raise ValueError("GitLab was selected but the URL points to github.com")
        if not _gitlab_host_from_netloc(h, gitlab_api_host):
            raise ValueError(
                f"GitLab was selected but the host is not a known GitLab instance: {h or '(missing)'}"
            )
        return "gitlab", normalize_gitlab_group_import_path(s, gitlab_api_host=gitlab_api_host)
    if "gitlab.com/" in low:
        if "github.com" in low:
            raise ValueError("GitLab was selected but the text looks like a GitHub URL")
        return "gitlab", normalize_gitlab_group_import_path(s, gitlab_api_host=gitlab_api_host)
    if "/" in s:
        return "gitlab", _validate_gitlab_path(s)
    return "gitlab", _validate_gitlab_path(s)


def _normalize_import_org_bitbucket_only(raw: str) -> tuple[str, str]:
    s = raw.strip()
    low = s.lower()
    if low.startswith(("http://", "https://")):
        parsed = urlparse(s)
        if (parsed.hostname or "").lower().removeprefix("www.") != "bitbucket.org":
            raise ValueError("Bitbucket was selected but the URL is not on bitbucket.org")
        return "bitbucket", normalize_bitbucket_workspace_import_path(s)
    if "bitbucket.org/" in low:
        return "bitbucket", normalize_bitbucket_workspace_import_path(s)
    if "/" in s:
        raise ValueError("Bitbucket workspace import expects a single workspace slug or a bitbucket.org URL")
    return "bitbucket", gh.normalize_github_org_slug(s)


def _normalize_import_org_gitea_only(raw: str, *, gitea_api_host: str) -> tuple[str, str]:
    s = raw.strip()
    low = s.lower()
    if low.startswith(("http://", "https://")):
        parsed = urlparse(s)
        h = (parsed.hostname or "").lower().removeprefix("www.")
        if h == "github.com":
            raise ValueError("Gitea was selected but the URL points to github.com")
        if not _gitea_host_from_netloc(h, gitea_api_host):
            raise ValueError(
                f"Gitea was selected but the host is not a known Gitea instance: {h or '(missing)'}",
            )
        return "gitea", normalize_gitea_group_import_path(s, gitea_api_host=gitea_api_host)
    if "/" in s:
        return "gitea", _validate_gitlab_path(s)
    return "gitea", _validate_gitlab_path(s)


def normalize_import_org_input(
    raw: str,
    *,
    gitlab_api_host: str = "gitlab.com",
    gitea_api_host: str = "codeberg.org",
    force_git_provider: str | None = None,
) -> tuple[str, str]:
    """
    Resolve dashboard/API ``import-org`` input to ``(git_provider, org_or_group_path)``.

    Plain slugs without a URL remain **GitHub** organizations for backwards compatibility.
    A path containing ``/`` without a recognized host is treated as a **GitLab** group path (``a/b``).

    When ``force_git_provider`` is set, only that provider's rules apply.
    """
    s = raw.strip()
    if not s:
        raise ValueError("organization is empty")
    fp = (force_git_provider or "").strip().lower()
    if fp in ("github", "gh"):
        return _normalize_import_org_github_only(s)
    if fp in ("gitlab", "gl"):
        return _normalize_import_org_gitlab_only(s, gitlab_api_host=gitlab_api_host)
    if fp in ("bitbucket", "bb"):
        return _normalize_import_org_bitbucket_only(s)
    if fp == "gitea":
        return _normalize_import_org_gitea_only(s, gitea_api_host=gitea_api_host)
    if fp:
        raise ValueError("unsupported force_git_provider for organization import")

    low = s.lower()
    if low.startswith(("http://", "https://")):
        parsed = urlparse(s)
        h = (parsed.hostname or "").lower().removeprefix("www.")
        if _gitlab_host_from_netloc(h, gitlab_api_host):
            return "gitlab", normalize_gitlab_group_import_path(s, gitlab_api_host=gitlab_api_host)
        if h == "github.com":
            return "github", gh.normalize_github_org_slug(s)
        if h == "bitbucket.org":
            return "bitbucket", normalize_bitbucket_workspace_import_path(s)
        if _gitea_host_from_netloc(h, gitea_api_host):
            return "gitea", normalize_gitea_group_import_path(s, gitea_api_host=gitea_api_host)
        raise ValueError(
            f"unsupported git host in URL: {h or '(missing)'} (supported: github.com, GitLab, bitbucket.org, Gitea)",
        )
    if "gitlab.com/" in low:
        return "gitlab", normalize_gitlab_group_import_path(s, gitlab_api_host=gitlab_api_host)
    if "bitbucket.org/" in low:
        return "bitbucket", normalize_bitbucket_workspace_import_path(s)
    if "/" in s:
        return "gitlab", _validate_gitlab_path(s)
    return "github", gh.normalize_github_org_slug(s)


def gitlab_group_api_id(group_path: str) -> str:
    """URL-encode ``group/sub`` → ``group%2Fsub`` for GitLab REST ``:id`` parameters."""
    return quote(group_path.strip(), safe="")


def web_repo_url(*, git_provider: str, org: str, repo: str, host: str | None = None) -> str:
    """Canonical HTTPS URL to the repository on the provider's UI."""
    p = normalize_provider(git_provider)
    if p == "github":
        return f"https://github.com/{quote(org, safe='/')}/{quote(repo, safe='/')}"
    if p == "bitbucket":
        return f"https://bitbucket.org/{quote(org, safe='/')}/{quote(repo, safe='/')}"
    if p == "gitea":
        h = (host or "codeberg.org").strip().lower().removeprefix("www.")
        return f"https://{h}/{quote(org, safe='/')}/{quote(repo, safe='/')}"
    if p == "gitlab":
        h = (host or "gitlab.com").strip().lower().removeprefix("www.")
        return f"https://{h}/{quote(org, safe='/')}/{quote(repo, safe='/')}"
    base = custom_git_clone_base(p)
    if base:
        tail = f"{quote(org.strip('/'), safe='/')}/{quote(repo.strip(), safe='/')}"
        b = base.rstrip("/") + "/"
        return urljoin(b, tail)
    return ""

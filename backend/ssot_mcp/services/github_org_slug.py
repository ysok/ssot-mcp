"""Normalize GitHub organization input (slug or github.com / github.com/orgs/... URL)."""

from __future__ import annotations

import re
from urllib.parse import urlparse

# First path segment on github.com that is never an org login for our purposes.
_RESERVED_PATH_ROOTS = frozenset(
    {
        "settings",
        "explore",
        "topics",
        "marketplace",
        "pricing",
        "features",
        "security",
        "enterprise",
        "team",
        "sponsors",
        "readme",
        "login",
        "signup",
        "pulls",
        "issues",
        "notifications",
        "new",
        "search",
        "apps",
        "organizations",
    }
)

_PLAIN_ORG = re.compile(r"^[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,38}[a-zA-Z0-9])?$")
# GitHub repo names: alphanumeric, dots, hyphens, underscores; 1–200 chars (practical cap).
_VALID_REPO_SEGMENT = re.compile(r"^[a-zA-Z0-9](?:[a-zA-Z0-9._-]{0,198}[a-zA-Z0-9])?$")

FALLBACK_REPO_ORG = "no-org"


def _valid_repo_segment(r: str) -> bool:
    if not r or r in (".", "..") or len(r) > 200:
        return False
    return _VALID_REPO_SEGMENT.match(r) is not None


def _fallback_org_and_repo(raw: str) -> tuple[str, str]:
    """When owner/repo cannot be inferred, use ``no-org`` and a best-effort repo slug."""
    s = raw.strip()
    tail = re.sub(r"^[a-zA-Z][a-zA-Z0-9+.-]*://[^/]+", "", s)
    parts = [p for p in tail.split("/") if p]
    repo = parts[-1] if parts else "repo"
    repo = repo.removesuffix(".git")
    repo = re.sub(r"[^a-zA-Z0-9._-]+", "", repo) or "repo"
    if len(repo) > 200:
        repo = repo[:200]
    return FALLBACK_REPO_ORG, repo


def _pair_owner_repo_or_fallback(owner: str, repo: str, raw_for_fallback: str) -> tuple[str, str]:
    o = owner.strip()
    r = repo.strip().removesuffix(".git").strip()
    if _PLAIN_ORG.match(o) and _valid_repo_segment(r):
        return o, r
    return _fallback_org_and_repo(raw_for_fallback)


def parse_github_repo_url(raw: str) -> tuple[str, str]:
    """
    Resolve ``(owner, repo)`` from a GitHub repository URL, SSH remote, or ``owner/repo`` shorthand.

    If the owner cannot be determined reliably, returns ``(no-org, <best-effort-repo>)`` per product rules.
    """
    s = raw.strip()
    if not s:
        raise ValueError("URL is empty")

    ssh = re.match(r"^git@github\.com:([^/\s]+)/([^/\s]+)(?:\.git)?\s*$", s, re.IGNORECASE)
    if ssh:
        seg = ssh.group(2).strip().removesuffix(".git").strip()
        return _pair_owner_repo_or_fallback(ssh.group(1), seg, s)

    low = s.lower()
    if "github.com" not in low and not low.startswith(("http://", "https://")):
        parts = [p.strip() for p in s.split("/") if p.strip()]
        if len(parts) == 2:
            return _pair_owner_repo_or_fallback(parts[0], parts[1], s)
        return _fallback_org_and_repo(s)

    url = s if s.startswith(("http://", "https://")) else f"https://{s}"
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower().removeprefix("www.")
    if host != "github.com":
        return _fallback_org_and_repo(s)

    parts = [p for p in parsed.path.split("/") if p]
    if len(parts) >= 2 and parts[0].lower() != "orgs":
        owner, reponame = parts[0], parts[1]
        if owner.lower() in _RESERVED_PATH_ROOTS:
            return _fallback_org_and_repo(s)
        return _pair_owner_repo_or_fallback(owner, reponame, s)

    return _fallback_org_and_repo(s)


def github_org_segment_valid_for_disk(org: str) -> bool:
    """Whether ``org`` is a valid single-segment GitHub org folder under ``sources/github/``."""
    s = org.strip()
    return bool(s and s not in (".", "..") and _PLAIN_ORG.match(s))


def github_repo_segment_valid_for_disk(repo: str) -> bool:
    """Whether ``repo`` is a valid GitHub repo folder name under ``sources/github/{org}/``."""
    r = repo.strip()
    return bool(r and r not in (".", "..") and _valid_repo_segment(r))


def normalize_github_org_slug(raw: str) -> str:
    """
    Accept:
    - ``my-org``
    - ``https://github.com/my-org`` or ``https://github.com/my-org/repositories``
    - ``https://github.com/orgs/my-org/repositories``
    """
    s = raw.strip()
    if not s:
        raise ValueError("organization is empty")
    low = s.lower()
    if "github.com" not in low and not low.startswith(("http://", "https://")):
        if not _PLAIN_ORG.match(s):
            raise ValueError("invalid organization name")
        return s
    url = s if s.startswith(("http://", "https://")) else f"https://{s}"
    parsed = urlparse(url)
    host = parsed.hostname or ""
    host = host.lower().removeprefix("www.")
    if host != "github.com":
        raise ValueError("URL must be on github.com")
    parts = [p for p in parsed.path.split("/") if p]
    if not parts:
        raise ValueError("GitHub URL must include the organization, e.g. https://github.com/acme")
    if parts[0] == "orgs":
        if len(parts) < 2:
            raise ValueError("expected /orgs/<name> in GitHub URL")
        slug = parts[1]
    else:
        slug = parts[0]
    if slug.lower() in _RESERVED_PATH_ROOTS:
        raise ValueError(f"'{slug}' is not an organization path")
    if not _PLAIN_ORG.match(slug):
        raise ValueError("invalid organization name in URL")
    return slug

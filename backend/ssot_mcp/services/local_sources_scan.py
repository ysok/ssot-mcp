"""Discover git working trees under ``DATA_ROOT/sources/{github|gitlab}/``."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from ssot_mcp.paths import _safe_segment, data_root, sources_dir_name
from ssot_mcp.services import repository_state
from ssot_mcp.services.git_providers import normalize_provider, scan_provider_slugs
from ssot_mcp.services.github_org_slug import github_org_segment_valid_for_disk, github_repo_segment_valid_for_disk
from ssot_mcp.services.repo_urls import _GITLAB_SEGMENT, validate_gitlab_org_key


def _utc_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def is_git_work_tree(path: Path) -> bool:
    """True if ``path`` looks like a git working tree (``.git`` file or directory)."""
    if not path.is_dir():
        return False
    return (path / ".git").exists()


def _registered_org_for_gitlab_folder(folder_name: str, registered: set[tuple[str, str, str]]) -> str | None:
    """If any GitLab DB row maps to this on-disk org folder via ``_safe_segment``, return that org."""
    matches = [o for o, _, gp in registered if gp == "gitlab" and _safe_segment(o) == folder_name]
    if not matches:
        return None
    return min(set(matches))


def _canonical_org_from_folder(folder_name: str, git_provider: str, registered: set[tuple[str, str, str]]) -> str:
    gp = normalize_provider(git_provider)
    if gp == "gitlab":
        hit = _registered_org_for_gitlab_folder(folder_name, registered)
        if hit is not None:
            return hit
    return folder_name.strip()


def _validate_org_for_provider(org: str, git_provider: str) -> tuple[bool, str | None]:
    gp = normalize_provider(git_provider)
    if gp == "github":
        if github_org_segment_valid_for_disk(org):
            return True, None
        return False, "Invalid GitHub organization folder name (expected a GitHub login-style slug)."
    if gp == "gitlab":
        try:
            validate_gitlab_org_key(org)
        except ValueError as e:
            return False, str(e)
        try:
            _safe_segment(org)
        except ValueError as e:
            return False, str(e)
        return True, None
    if github_org_segment_valid_for_disk(org):
        return True, None
    return False, "Invalid organization folder name for this custom source layout."


def _validate_repo_folder_name(repo: str, git_provider: str) -> tuple[bool, str | None]:
    gp = normalize_provider(git_provider)
    if gp != "gitlab":
        if github_repo_segment_valid_for_disk(repo):
            return True, None
        return False, "Invalid repository folder name for this source layout."
    seg = repo.strip()
    if not seg or seg in (".", "..") or len(seg) > 255:
        return False, "Invalid GitLab repository folder name."
    if not _GITLAB_SEGMENT.match(seg):
        return False, "Invalid GitLab repository folder name."
    return True, None


@dataclass(frozen=True)
class _ScannedRepo:
    name: str
    relative_path: str
    is_git: bool
    registered: bool
    importable: bool
    skip_reason: str | None


def scan_local_sources(db: Session) -> dict[str, Any]:
    """
    Walk ``sources/`` (github, gitlab, env-configured custom, and any other top-level provider folder on disk)
    for git working trees. Compares to the app DB to flag importable vs registered.
    """
    root = data_root()
    sources_root = root / "sources"
    registered = repository_state.registered_org_repo_provider_keys(db)
    providers_out: list[dict[str, Any]] = []
    total_git = 0
    total_new_importable = 0
    non_git_dirs = 0

    for git_provider in scan_provider_slugs(sources_root):
        gp = normalize_provider(git_provider)
        pdir = sources_root / sources_dir_name(gp)
        if not pdir.is_dir():
            providers_out.append({"git_provider": gp, "organizations": []})
            continue
        org_blocks: list[dict[str, Any]] = []
        try:
            org_entries = sorted(p for p in pdir.iterdir() if p.is_dir() and p.name not in (".", ".."))
        except OSError:
            org_entries = []
        for org_path in org_entries:
            org_folder = org_path.name
            org_canonical = _canonical_org_from_folder(org_folder, gp, registered)
            valid_org, org_err = _validate_org_for_provider(org_canonical, gp)
            repo_list: list[_ScannedRepo] = []
            try:
                repo_entries = sorted(r for r in org_path.iterdir() if r.is_dir() and r.name not in (".", ".."))
            except OSError:
                repo_entries = []
            for repo_path in repo_entries:
                rel = repo_path.relative_to(root)
                rel_s = rel.as_posix()
                is_git = is_git_work_tree(repo_path)
                if not is_git:
                    non_git_dirs += 1
                    continue
                total_git += 1
                repo_name = repo_path.name
                valid_repo, repo_err = _validate_repo_folder_name(repo_name, gp)
                reg_key = (org_canonical, repo_name, gp)
                registered_flag = reg_key in registered
                importable = valid_org and valid_repo and not registered_flag
                skip: str | None = None
                if not valid_org:
                    skip = org_err
                elif not valid_repo:
                    skip = repo_err
                elif registered_flag:
                    skip = "Already registered in the application database."
                if importable:
                    total_new_importable += 1
                repo_list.append(
                    _ScannedRepo(
                        name=repo_name,
                        relative_path=rel_s,
                        is_git=True,
                        registered=registered_flag,
                        importable=importable,
                        skip_reason=skip,
                    )
                )
            registered_n = sum(1 for r in repo_list if r.registered)
            importable_only = [
                {"name": r.name, "relative_path": r.relative_path}
                for r in repo_list
                if r.importable
            ]
            org_blocks.append(
                {
                    "org": org_canonical,
                    "org_folder": org_folder,
                    "valid_org": valid_org,
                    "org_skip_reason": org_err,
                    "repo_count": len(repo_list),
                    "registered_count": registered_n,
                    "new_importable_count": sum(1 for r in repo_list if r.importable),
                    "importable_repos": importable_only,
                }
            )
        providers_out.append({"git_provider": gp, "organizations": org_blocks})

    return {
        "data_root": str(root),
        "scanned_at": _utc_iso(),
        "providers": providers_out,
        "totals": {
            "git_repositories": total_git,
            "new_importable": total_new_importable,
            "non_git_directories_skipped": non_git_dirs,
        },
    }


def assert_git_repo_on_disk(org: str, repo: str, git_provider: str) -> Path:
    """Return ``repo_source_dir`` if it is a git working tree; raise ``ValueError`` otherwise."""
    from ssot_mcp.paths import repo_source_dir

    gp = normalize_provider(git_provider)
    dest = repo_source_dir(org, repo, git_provider=gp)
    if not is_git_work_tree(dest):
        raise ValueError(f"not a git working tree: {dest}")
    return dest

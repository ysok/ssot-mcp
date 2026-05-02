from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.orm import Session

from ssot_mcp.services import repository_state
from ssot_mcp.services.local_sources_scan import assert_git_repo_on_disk, is_git_work_tree, scan_local_sources


def _touch_git(p: Path) -> None:
    (p / ".git").mkdir(parents=True)


def test_is_git_work_tree(tmp_path: Path) -> None:
    repo = tmp_path / "r"
    repo.mkdir()
    assert not is_git_work_tree(repo)
    _touch_git(repo)
    assert is_git_work_tree(repo)


def test_scan_finds_custom_provider_when_configured(
    monkeypatch: pytest.MonkeyPatch, tmp_data_root: Path, db_session: Session
) -> None:
    from ssot_mcp.config import get_settings
    from ssot_mcp.services.git_providers import invalidate_custom_git_sources_cache

    monkeypatch.setenv("SSOT_MCP_CUSTOM_GIT_SOURCES", "mygit|https://git.example.com")
    get_settings.cache_clear()
    invalidate_custom_git_sources_cache()
    tree = tmp_data_root / "sources" / "mygit" / "acme" / "hello"
    tree.mkdir(parents=True)
    _touch_git(tree)
    body = scan_local_sources(db_session)
    block = next(p for p in body["providers"] if p["git_provider"] == "mygit")
    assert block["organizations"][0]["org"] == "acme"
    assert block["organizations"][0]["importable_repos"][0]["name"] == "hello"


def test_scan_finds_my_git_folder_without_env(tmp_data_root: Path, db_session: Session) -> None:
    """Disk-only ``sources/my-git/`` is scanned without SSOT_MCP_CUSTOM_GIT_SOURCES."""
    tree = tmp_data_root / "sources" / "my-git" / "my-org" / "repo-a"
    tree.mkdir(parents=True)
    _touch_git(tree)
    body = scan_local_sources(db_session)
    block = next(p for p in body["providers"] if p["git_provider"] == "my-git")
    assert block["organizations"][0]["org"] == "my-org"
    assert block["organizations"][0]["repo_count"] == 1
    assert block["organizations"][0]["registered_count"] == 0
    assert len(block["organizations"][0]["importable_repos"]) == 1


def test_scan_finds_github_repos_and_new_count(tmp_data_root: Path, db_session: Session) -> None:
    gh = tmp_data_root / "sources" / "github" / "acme" / "hello"
    gh.mkdir(parents=True)
    _touch_git(gh)
    noise = tmp_data_root / "sources" / "github" / "acme" / "not-git"
    noise.mkdir()
    body = scan_local_sources(db_session)
    assert body["totals"]["git_repositories"] == 1
    assert body["totals"]["new_importable"] == 1
    assert body["totals"]["non_git_directories_skipped"] == 1
    orgs = body["providers"][0]["organizations"]
    assert len(orgs) == 1
    assert orgs[0]["org"] == "acme"
    assert orgs[0]["repo_count"] == 1
    assert orgs[0]["registered_count"] == 0
    assert orgs[0]["importable_repos"][0]["name"] == "hello"


def test_scan_marks_registered_github(tmp_data_root: Path, db_session: Session) -> None:
    gh = tmp_data_root / "sources" / "github" / "acme" / "hello"
    gh.mkdir(parents=True)
    _touch_git(gh)
    repository_state.upsert_pending(db_session, "acme", "hello", git_provider="github")
    body = scan_local_sources(db_session)
    assert body["totals"]["new_importable"] == 0
    org0 = body["providers"][0]["organizations"][0]
    assert org0["registered_count"] == 1
    assert org0["new_importable_count"] == 0
    assert org0["importable_repos"] == []


def test_scan_gitlab_org_resolves_from_db_folder(tmp_data_root: Path, db_session: Session) -> None:
    """DB org ``acme/sub`` maps to on-disk folder ``acme_sub`` via ``_safe_segment``."""
    from ssot_mcp.paths import _safe_segment

    assert _safe_segment("acme/sub") == "acme_sub"
    gl = tmp_data_root / "sources" / "gitlab" / "acme_sub" / "proj"
    gl.mkdir(parents=True)
    _touch_git(gl)
    repository_state.upsert_pending(db_session, "acme/sub", "proj", git_provider="gitlab")
    body = scan_local_sources(db_session)
    gitlab_block = next(p for p in body["providers"] if p["git_provider"] == "gitlab")
    org = gitlab_block["organizations"][0]
    assert org["org"] == "acme/sub"
    assert org["registered_count"] == 1
    assert org["importable_repos"] == []


def test_assert_git_repo_on_disk_ok(tmp_data_root: Path, monkeypatch) -> None:
    monkeypatch.setenv("DATA_ROOT", str(tmp_data_root))
    gh = tmp_data_root / "sources" / "github" / "acme" / "hello"
    gh.mkdir(parents=True)
    _touch_git(gh)
    p = assert_git_repo_on_disk("acme", "hello", "github")
    assert p == gh


def test_assert_git_repo_on_disk_missing(tmp_data_root: Path, monkeypatch) -> None:
    monkeypatch.setenv("DATA_ROOT", str(tmp_data_root))
    try:
        assert_git_repo_on_disk("acme", "nope", "github")
    except ValueError as e:
        assert "not a git working tree" in str(e)
    else:
        raise AssertionError("expected ValueError")


def test_registered_org_repo_provider_keys(db_session: Session) -> None:
    repository_state.upsert_pending(db_session, "a", "r1", git_provider="github")
    repository_state.upsert_pending(db_session, "b", "r2", git_provider="gitlab")
    keys = repository_state.registered_org_repo_provider_keys(db_session)
    assert ("a", "r1", "github") in keys
    assert ("b", "r2", "gitlab") in keys


def test_scan_api_endpoint(client, tmp_path: Path) -> None:
    """Client fixture uses its own DATA_ROOT under tmp_path/d."""
    root = tmp_path / "d"
    gh = root / "sources" / "github" / "scanme" / "r1"
    gh.mkdir(parents=True)
    (gh / ".git").mkdir()
    r = client.post("/scan/local-sources", json={})
    assert r.status_code == 200
    body = r.json()
    assert body["totals"]["git_repositories"] >= 1
    assert any(
        o["org"] == "scanme" and any(x["name"] == "r1" for x in o["importable_repos"])
        for p in body["providers"]
        for o in p["organizations"]
    )


def test_import_local_repos_rejects_missing_git_dir(client, tmp_path: Path) -> None:
    root = tmp_path / "d"
    (root / "sources" / "github" / "x" / "y").mkdir(parents=True)
    r = client.post(
        "/import/local-repos",
        json={"repos": [{"org": "x", "repo": "y", "git_provider": "github"}]},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["imported_count"] == 0
    assert body["error_count"] == 1


def test_import_local_repos_api(client, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "d"
    gh = root / "sources" / "github" / "imporg" / "r1"
    gh.mkdir(parents=True)
    (gh / ".git").mkdir()
    trigger = AsyncMock(return_value="flow-local-1")
    mock_tr = MagicMock()
    mock_tr.trigger_process_repository = trigger
    monkeypatch.setattr("ssot_mcp.api.routers.repo_import.get_trigger", lambda: mock_tr)

    r = client.post(
        "/import/local-repos",
        json={"repos": [{"org": "imporg", "repo": "r1", "git_provider": "github"}]},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["imported_count"] == 1
    assert body["error_count"] == 0
    assert body["imported"][0]["flow_run_id"] == "flow-local-1"
    trigger.assert_awaited_once_with("imporg", "r1")

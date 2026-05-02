from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest
from git.remote import Remote

from ssot_mcp.services.clone_service import clone_or_pull


def _run_git(*args: str, cwd: Path | None = None) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def test_clone_or_pull_existing_tree_skips_custom_base_url(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Manual ``sources/my-git/o/r`` with origin: no ``https_clone_url`` when tree exists (no custom env)."""
    monkeypatch.delenv("SSOT_MCP_CUSTOM_GIT_SOURCES", raising=False)
    data = tmp_path / "app"
    monkeypatch.setenv("DATA_ROOT", str(data))
    bare = tmp_path / "origin.git"
    _run_git("init", "--bare", str(bare))
    dest = data / "sources" / "my-git" / "o" / "r"
    dest.parent.mkdir(parents=True, exist_ok=True)
    _run_git("clone", str(bare), str(dest))
    with patch.object(Remote, "pull", return_value=None):
        out = clone_or_pull("o", "r", git_provider="my-git")
    assert Path(out).resolve() == dest.resolve()

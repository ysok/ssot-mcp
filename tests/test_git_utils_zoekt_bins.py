from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from ssot_mcp.services.git_utils import git_head
from ssot_mcp.services.zoekt_bins import zoekt_git_index_bin, zoekt_search_bin


def test_git_head_no_dot_git(tmp_path: Path) -> None:
    assert git_head(tmp_path) is None


def test_git_head_success(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    proc = subprocess.CompletedProcess(args=["git", "rev-parse", "HEAD"], returncode=0, stdout="abc123\n", stderr="")
    with patch("ssot_mcp.services.git_utils.subprocess.run", return_value=proc) as run:
        out = git_head(tmp_path)
    run.assert_called_once()
    assert out == "abc123"


def test_git_head_subprocess_error(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    with patch(
        "ssot_mcp.services.git_utils.subprocess.run",
        side_effect=subprocess.CalledProcessError(1, "git"),
    ):
        assert git_head(tmp_path) is None


def test_zoekt_bins_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ZOEKT_GIT_INDEX_BIN", raising=False)
    monkeypatch.delenv("ZOEKT_SEARCH_BIN", raising=False)
    assert zoekt_git_index_bin() == "zoekt-git-index"
    assert zoekt_search_bin() == "zoekt"


def test_zoekt_bins_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ZOEKT_GIT_INDEX_BIN", "/opt/zoekt-git-index")
    monkeypatch.setenv("ZOEKT_SEARCH_BIN", "/opt/zoekt")
    assert zoekt_git_index_bin() == "/opt/zoekt-git-index"
    assert zoekt_search_bin() == "/opt/zoekt"

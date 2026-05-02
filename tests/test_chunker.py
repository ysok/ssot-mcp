from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

from ssot_mcp.paths import repo_source_dir
from ssot_mcp.services.chunker import write_chunks


def test_write_chunks_empty_repo(tmp_data_root):
    os.environ["DATA_ROOT"] = str(tmp_data_root)
    org, repo = "o", "r"
    root = repo_source_dir(org, repo)
    root.mkdir(parents=True)
    subprocess.run(["git", "init"], cwd=str(root), check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "t@t"],
        cwd=str(root),
        check=True,
        capture_output=True,
    )
    subprocess.run(["git", "config", "user.name", "t"], cwd=str(root), check=True, capture_output=True)
    Path(root, "README.md").write_text("# hi\nline2\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=str(root), check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=str(root), check=True, capture_output=True)
    out = write_chunks(org, repo)
    lines = out.read_text(encoding="utf-8").strip().splitlines()
    assert lines
    row = json.loads(lines[0])
    assert row["relative_path"] == "README.md"
    assert "text" in row

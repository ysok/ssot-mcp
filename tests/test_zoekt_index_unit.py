from __future__ import annotations

from pathlib import Path

import pytest

from ssot_mcp.services import zoekt_index


def test_build_zoekt_index_raises_without_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    (tmp_path / "sources" / "github" / "org" / "repo").mkdir(parents=True)
    with pytest.raises(FileNotFoundError, match="missing git checkout"):
        zoekt_index.build_zoekt_index("org", "repo")

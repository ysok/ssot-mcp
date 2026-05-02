from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from ssot_mcp.services import zoekt_search


def test_parse_zoekt_output_file_line_snippet() -> None:
    hits = zoekt_search._parse_zoekt_output("o/r", "foo/bar.go:12:hello world\n", 5)
    assert len(hits) == 1
    assert hits[0].file == "foo/bar.go"
    assert hits[0].line == 12
    assert "hello" in hits[0].snippet


def test_parse_zoekt_skips_hash_and_limits() -> None:
    body = "\n".join(f"src/f.go:{i}:line{i}" for i in range(10))
    hits = zoekt_search._parse_zoekt_output("o/r", "# skip\n" + body, 3)
    assert len(hits) == 3


def test_parse_zoekt_plain_line() -> None:
    hits = zoekt_search._parse_zoekt_output("o/r", "no-colon-line\n", 5)
    assert len(hits) == 1
    assert hits[0].snippet == "no-colon-line"


def test_lexical_search_subprocess_ok(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    shard = tmp_path / "zoekt"
    shard.mkdir()
    (shard / "shardfile").write_text("x")
    monkeypatch.setattr(zoekt_search, "zoekt_shard_dir", lambda *a, **k: shard)
    cp = subprocess.CompletedProcess(args=[], returncode=0, stdout="a/b.go:1:ok\n", stderr="")
    monkeypatch.setattr("ssot_mcp.services.zoekt_search.subprocess.run", lambda *a, **k: cp)
    hits = zoekt_search.lexical_search("o", "r", "q", limit=5)
    assert len(hits) == 1 and hits[0].snippet == "ok"


def test_lexical_search_bad_returncode(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    shard = tmp_path / "z"
    shard.mkdir()
    (shard / "f").write_text("1")
    monkeypatch.setattr(zoekt_search, "zoekt_shard_dir", lambda *a, **k: shard)
    cp = subprocess.CompletedProcess(args=[], returncode=2, stdout="x", stderr="")
    monkeypatch.setattr("ssot_mcp.services.zoekt_search.subprocess.run", lambda *a, **k: cp)
    assert zoekt_search.lexical_search("o", "r", "q") == []

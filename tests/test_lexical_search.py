from __future__ import annotations

from pathlib import Path

import pytest

from ssot_mcp.search import lexical
from ssot_mcp.services.zoekt_search import LexicalHit


def test_lexical_org_search_missing_index(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(lexical, "index_org_root", lambda *a, **k: tmp_path / "missing")
    assert lexical.lexical_org_search("acme", "q") == []


def test_lexical_repo_search_wraps_hits(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_lexical_search(
        org: str, repo: str, query: str, limit: int = 20, *, git_provider: str = "github"
    ) -> list[LexicalHit]:
        return [LexicalHit(repository=f"{org}/{repo}", file="f.go", line=1, snippet="body")]

    monkeypatch.setattr(lexical, "lexical_search", fake_lexical_search)
    hits = lexical.lexical_repo_search("o", "r", "query")
    assert len(hits) == 1
    assert hits[0].score == 1.0 and hits[0].file == "f.go" and hits[0].snippet == "body"

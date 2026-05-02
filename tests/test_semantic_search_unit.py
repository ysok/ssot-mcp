from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from ssot_mcp.search import semantic


def test_semantic_org_search_no_matching_collections(monkeypatch: pytest.MonkeyPatch) -> None:
    client = MagicMock()
    client.list_collections.return_value = []
    monkeypatch.setattr(semantic, "get_chroma_client", lambda: client)
    monkeypatch.setattr(semantic, "chromadb_call_with_retry", lambda fn, **kw: fn())
    assert semantic.semantic_org_search("acme", "query") == []

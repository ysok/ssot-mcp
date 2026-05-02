"""Tests for Chroma SQLite busy/lock detection and retry helper."""

from __future__ import annotations

import sqlite3

import pytest

from ssot_mcp.services.chroma_store import chromadb_call_with_retry, is_chroma_sqlite_lock_error


def test_is_chroma_sqlite_lock_error_sqlite_operational() -> None:
    assert is_chroma_sqlite_lock_error(sqlite3.OperationalError("database is locked"))
    assert is_chroma_sqlite_lock_error(sqlite3.OperationalError("database table is locked"))


def test_is_chroma_sqlite_lock_error_chroma_internal_message() -> None:
    class FakeInternal(Exception):
        pass

    exc = FakeInternal("error returned from database: (code: 5) database is locked")
    assert is_chroma_sqlite_lock_error(exc)


def test_is_chroma_sqlite_lock_error_negative() -> None:
    assert not is_chroma_sqlite_lock_error(ValueError("nope"))
    assert not is_chroma_sqlite_lock_error(RuntimeError("other"))


def test_chromadb_call_with_retry_succeeds_second_try(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SSOT_MCP_CHROMA_LOCK_RETRIES", "5")
    monkeypatch.setenv("SSOT_MCP_CHROMA_LOCK_SLEEP_SEC", "0")
    calls = {"n": 0}

    def flaky() -> int:
        calls["n"] += 1
        if calls["n"] < 2:
            raise sqlite3.OperationalError("database is locked")
        return 42

    assert chromadb_call_with_retry(flaky, what="test") == 42
    assert calls["n"] == 2


def test_chromadb_call_with_retry_propagates_non_lock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SSOT_MCP_CHROMA_LOCK_RETRIES", "3")
    monkeypatch.setenv("SSOT_MCP_CHROMA_LOCK_SLEEP_SEC", "0")

    def bad() -> None:
        raise ValueError("not a lock")

    with pytest.raises(ValueError, match="not a lock"):
        chromadb_call_with_retry(bad, what="test")

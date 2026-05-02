"""Tests for embed duration heuristics (logging only)."""

import pytest

from ssot_mcp.services.chroma_store import estimate_embed_from_manifest_bytes, estimate_embed_wall_seconds


def test_estimate_zero_chunks() -> None:
    assert estimate_embed_wall_seconds(0, 0) == 0.0


def test_estimate_monotonic_chunks(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SSOT_MCP_EMBED_ESTIMATE_MODEL_LOAD_SEC", "10")
    monkeypatch.setenv("SSOT_MCP_EMBED_ESTIMATE_CHUNKS_PER_SEC", "100")
    monkeypatch.setenv("SSOT_MCP_EMBED_ESTIMATE_UPSERT_CHUNKS_PER_SEC", "10000")
    a = estimate_embed_wall_seconds(100, 100 * 500)
    b = estimate_embed_wall_seconds(200, 200 * 500)
    assert b > a


def test_estimate_long_avg_chunk_boost(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SSOT_MCP_EMBED_ESTIMATE_MODEL_LOAD_SEC", "20")
    monkeypatch.setenv("SSOT_MCP_EMBED_ESTIMATE_CHUNKS_PER_SEC", "100")
    monkeypatch.setenv("SSOT_MCP_EMBED_ESTIMATE_UPSERT_CHUNKS_PER_SEC", "100000")
    short = estimate_embed_wall_seconds(100, 100 * 1000)
    long_txt = estimate_embed_wall_seconds(100, 100 * 20000)
    assert long_txt > short


def test_estimate_respects_floor(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SSOT_MCP_EMBED_ESTIMATE_MODEL_LOAD_SEC", "0")
    monkeypatch.setenv("SSOT_MCP_EMBED_ESTIMATE_CHUNKS_PER_SEC", "100000")
    monkeypatch.setenv("SSOT_MCP_EMBED_ESTIMATE_UPSERT_CHUNKS_PER_SEC", "1000000")
    assert estimate_embed_wall_seconds(1, 10) >= 8.0


def test_estimate_from_manifest_bytes_matches_derived_counts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SSOT_MCP_EMBED_ESTIMATE_BYTES_PER_CHUNK", "1400")
    sz = 1_400_000
    approx_n = sz // 1400
    approx_chars = int(sz * 0.72)
    assert estimate_embed_from_manifest_bytes(0) == 0.0
    assert estimate_embed_from_manifest_bytes(-1) == 0.0
    assert estimate_embed_from_manifest_bytes(sz) == estimate_embed_wall_seconds(approx_n, approx_chars)

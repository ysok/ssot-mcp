from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


def test_internal_chunks_happy(client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    from ssot_mcp.paths import chunk_manifest_path

    p = chunk_manifest_path("acme", "svc")
    p.parent.mkdir(parents=True, exist_ok=True)
    row = {"relative_path": "src/a.py", "text": "hello"}
    p.write_text(json.dumps(row) + "\n", encoding="utf-8")
    r = client.get("/internal/chunks", params={"org": "acme", "repo": "svc", "path": "src/a.py"})
    assert r.status_code == 200
    body = r.json()
    assert body["path"] == "src/a.py"
    assert len(body["chunks"]) == 1


def test_internal_chunks_missing_manifest(client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    r = client.get("/internal/chunks", params={"org": "acme", "repo": "svc", "path": "x"})
    assert r.status_code == 404


def test_internal_dependencies_route(client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    root = tmp_path / "sources" / "github" / "acme" / "svc"
    root.mkdir(parents=True)
    (root / "go.mod").write_text("module x\n")
    r = client.get("/internal/dependencies", params={"org": "acme", "repo": "svc"})
    assert r.status_code == 200
    assert r.json()["manifests"]


def test_internal_cross_deps_ok(client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    from ssot_mcp.paths import cross_deps_dir

    p = cross_deps_dir("acme", "svc") / "edges.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"edges": []}), encoding="utf-8")
    r = client.get("/internal/cross-deps", params={"org": "acme", "repo": "svc"})
    assert r.status_code == 200


def test_internal_cross_deps_missing(client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    r = client.get("/internal/cross-deps", params={"org": "acme", "repo": "svc"})
    assert r.status_code == 404

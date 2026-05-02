from __future__ import annotations

import json
import os
from pathlib import Path
from unittest.mock import patch

import pytest

from ssot_mcp.services.dependencies import scan_dependencies


def _write_repo(tmp_path: Path, org: str, repo: str) -> Path:
    root = tmp_path / "sources" / "github" / org / repo
    root.mkdir(parents=True)
    return root


def test_scan_dependencies_empty_manifests(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    _write_repo(tmp_path, "acme", "svc")
    out = scan_dependencies("acme", "svc")
    assert out["manifests"] == []


def test_scan_dependencies_package_json(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    root = _write_repo(tmp_path, "acme", "svc")
    (root / "package.json").write_text(
        json.dumps({"name": "pkg", "dependencies": {"lodash": "1"}, "devDependencies": {"jest": "1"}})
    )
    out = scan_dependencies("acme", "svc")
    assert len(out["manifests"]) == 1
    m = out["manifests"][0]
    assert m["kind"] == "npm"
    assert m["name"] == "pkg"
    assert "lodash" in m["dependencies"]


def test_scan_dependencies_package_json_invalid(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    root = _write_repo(tmp_path, "acme", "svc")
    (root / "package.json").write_text("{not json")
    out = scan_dependencies("acme", "svc")
    assert out["manifests"][0].get("error") == "invalid_json"


def test_scan_dependencies_requirements(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    root = _write_repo(tmp_path, "acme", "svc")
    (root / "requirements.txt").write_text("requests>=2\n# comment\n\nflask\n")
    out = scan_dependencies("acme", "svc")
    kinds = [m["kind"] for m in out["manifests"]]
    assert "pip" in kinds
    pip = next(m for m in out["manifests"] if m["kind"] == "pip")
    assert any("requests>=" in line for line in pip["lines"])


def test_scan_dependencies_preview_manifest(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    root = _write_repo(tmp_path, "acme", "svc")
    (root / "go.mod").write_text("module example.com/x\n")
    out = scan_dependencies("acme", "svc")
    assert out["manifests"][0]["kind"] == "go"
    assert "module" in out["manifests"][0]["preview"]


def test_scan_dependencies_read_text_oserror(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    root = _write_repo(tmp_path, "acme", "svc")
    (root / "go.mod").write_text("x")

    def boom(*a, **k):
        raise OSError("denied")

    with patch.object(Path, "read_text", boom):
        out = scan_dependencies("acme", "svc")
    assert out["manifests"] == []

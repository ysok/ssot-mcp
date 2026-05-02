"""Cross-repo edge detection from root manifests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ssot_mcp.services.cross_deps import compute_cross_repo_edges, materialize_cross_deps


@pytest.fixture
def data_root_tmp(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    root = tmp_path / "data"
    root.mkdir()
    monkeypatch.setenv("DATA_ROOT", str(root))
    return root


def test_compute_go_mod_edge_to_sibling(data_root_tmp: Path) -> None:
    org = "acme"
    gh = data_root_tmp / "sources" / "github" / org
    (gh / "svc-a").mkdir(parents=True)
    (gh / "svc-b").mkdir(parents=True)
    go = gh / "svc-a" / "go.mod"
    go.write_text(
        "module example.com/a\n\ngo 1.21\n\n"
        "require github.com/acme/svc-b v0.0.0\n",
        encoding="utf-8",
    )
    out = compute_cross_repo_edges(org, "svc-a", git_head="abc123")
    assert out["edges"] == [
        {
            "to": "svc-b",
            "kind": "go.mod",
            "source_file": "go.mod",
            "reference": "github.com/acme/svc-b",
        }
    ]


def test_no_edge_when_target_not_sibling(data_root_tmp: Path) -> None:
    org = "acme"
    gh = data_root_tmp / "sources" / "github" / org
    (gh / "only").mkdir(parents=True)
    go = gh / "only" / "go.mod"
    go.write_text("require github.com/acme/other v1.0.0\n", encoding="utf-8")
    out = compute_cross_repo_edges(org, "only", git_head="1")
    assert out["edges"] == []


def test_package_json_github_colon(data_root_tmp: Path) -> None:
    org = "acme"
    gh = data_root_tmp / "sources" / "github" / org
    (gh / "ui").mkdir(parents=True)
    (gh / "lib").mkdir(parents=True)
    pkg = gh / "ui" / "package.json"
    pkg.write_text(
        json.dumps({"dependencies": {"x": "github:acme/lib#semver"}}),
        encoding="utf-8",
    )
    out = compute_cross_repo_edges(org, "ui", git_head="h")
    assert any(e["to"] == "lib" and e["kind"] == "package.json" for e in out["edges"])


def test_materialize_writes_files(data_root_tmp: Path) -> None:
    org = "acme"
    gh = data_root_tmp / "sources" / "github" / org
    (gh / "a").mkdir(parents=True)
    (gh / "b").mkdir(parents=True)
    (gh / "a" / "go.mod").write_text("require github.com/acme/b v1\n", encoding="utf-8")
    p = materialize_cross_deps(org, "a", git_head="deadbeef")
    assert p.is_file()
    marker = p.parent / "cross_deps_head.txt"
    assert marker.read_text(encoding="utf-8").strip() == "deadbeef"
    data = json.loads(p.read_text(encoding="utf-8"))
    assert data["git_head"] == "deadbeef"
    assert len(data["edges"]) == 1

from __future__ import annotations

import os

from ssot_mcp.paths import chunk_manifest_path, index_org_root, repo_source_dir, semantic_dir


def test_paths_layout(tmp_data_root):
    os.environ["DATA_ROOT"] = str(tmp_data_root)
    assert "sources/github/acme" in str(repo_source_dir("acme", "svc")).replace("\\", "/")
    assert "semantic/acme/svc" in str(semantic_dir("acme", "svc")).replace("\\", "/")
    assert chunk_manifest_path("acme", "svc") == semantic_dir("acme", "svc") / "chunks.jsonl"
    assert "index/acme" in str(index_org_root("acme")).replace("\\", "/")


def test_paths_custom_provider_nested_semantic(tmp_data_root):
    os.environ["DATA_ROOT"] = str(tmp_data_root)
    assert "sources/mygit/acme/svc" in str(repo_source_dir("acme", "svc", git_provider="mygit")).replace("\\", "/")
    assert "semantic/mygit/acme/svc" in str(semantic_dir("acme", "svc", git_provider="mygit")).replace("\\", "/")

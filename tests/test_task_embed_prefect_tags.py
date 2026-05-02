"""Prefect task_embed tag / concurrency-limit wiring (reload picks up env)."""

from __future__ import annotations

import importlib

import pytest


def _reload_process_repository():
    """Reload task modules so ``@task(**_task_embed_task_kwargs())`` and re-exports see current env."""
    import sys

    embed_m = "ssot_mcp.workflows.tasks.embed"
    tasks_m = "ssot_mcp.workflows.tasks"
    flow_m = "ssot_mcp.workflows.process_repository"
    if embed_m in sys.modules:
        importlib.reload(sys.modules[embed_m])
    if tasks_m in sys.modules:
        importlib.reload(sys.modules[tasks_m])
    if flow_m in sys.modules:
        return importlib.reload(sys.modules[flow_m])
    importlib.import_module(embed_m)
    importlib.import_module(tasks_m)
    return importlib.import_module(flow_m)


def test_task_embed_no_concurrency_tag_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SSOT_MCP_EMBED_CONCURRENCY_ENABLED", raising=False)
    monkeypatch.delenv("SSOT_MCP_DISABLE_EMBED_CONCURRENCY_TAG", raising=False)
    monkeypatch.delenv("SSOT_MCP_EMBED_CONCURRENCY_TAG", raising=False)
    m = _reload_process_repository()
    tags = getattr(m.task_embed, "tags", ()) or ()
    assert "ssot-mcp-embedding" not in tags


def test_task_embed_concurrency_tag_when_enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SSOT_MCP_EMBED_CONCURRENCY_ENABLED", "1")
    monkeypatch.delenv("SSOT_MCP_DISABLE_EMBED_CONCURRENCY_TAG", raising=False)
    monkeypatch.delenv("SSOT_MCP_EMBED_CONCURRENCY_TAG", raising=False)
    m = _reload_process_repository()
    tags = getattr(m.task_embed, "tags", ()) or ()
    assert "ssot-mcp-embedding" in tags


def test_task_embed_concurrency_tag_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SSOT_MCP_EMBED_CONCURRENCY_ENABLED", "1")
    monkeypatch.setenv("SSOT_MCP_DISABLE_EMBED_CONCURRENCY_TAG", "1")
    monkeypatch.delenv("SSOT_MCP_EMBED_CONCURRENCY_TAG", raising=False)
    m = _reload_process_repository()
    tags = getattr(m.task_embed, "tags", ()) or ()
    assert "ssot-mcp-embedding" not in tags


def test_task_embed_custom_concurrency_tag(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SSOT_MCP_EMBED_CONCURRENCY_ENABLED", "1")
    monkeypatch.delenv("SSOT_MCP_DISABLE_EMBED_CONCURRENCY_TAG", raising=False)
    monkeypatch.setenv("SSOT_MCP_EMBED_CONCURRENCY_TAG", "my-gpu-serial")
    m = _reload_process_repository()
    tags = getattr(m.task_embed, "tags", ()) or ()
    assert "my-gpu-serial" in tags

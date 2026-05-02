"""Prefect task: embed chunk manifest into Chroma."""

from __future__ import annotations

import os
import time
from typing import Any

from prefect import get_run_logger, task

from ssot_mcp.models.db import SessionLocal
from ssot_mcp.models.repository import WorkflowStep
from ssot_mcp.paths import chunk_manifest_path, repo_source_dir, semantic_dir
from ssot_mcp.services import repository_state
from ssot_mcp.services.chroma_store import embed_chunks_file
from ssot_mcp.services.embed_model import describe_torch_embedding_environment
from ssot_mcp.services.git_utils import git_head
from ssot_mcp.services.workflow_resume import step_completed_through


def _embed_concurrency_tag_enabled() -> bool:
    """Opt-in: tag + Prefect task-run limit can leave task_embed Pending if slots are busy; default off."""
    v = (os.environ.get("SSOT_MCP_EMBED_CONCURRENCY_ENABLED") or "").strip().lower()
    return v in ("1", "true", "yes", "on")


def _task_embed_task_kwargs() -> dict[str, Any]:
    """
    Prefect task options for ``task_embed``.

    Embeddings use ``get_sentence_transformer()`` — **one loaded model per worker process**, reused
    for every ``task_embed`` in that process. Process work pools usually run **each flow in its own
    subprocess**, so many concurrent flows can mean **many VRAM copies**. Optional: set
    ``SSOT_MCP_EMBED_CONCURRENCY_ENABLED=1`` and configure a Prefect **task-run concurrency limit**
    (see ``worker_entrypoint.sh``) to cap concurrent ``task_embed`` cluster-wide. For concurrent
    ``encode`` in **one** process, use ``sentence_transformer_encode`` in ``embed_model``.
    """
    kwargs: dict[str, Any] = {
        "name": "task_embed",
        "retries": 1,
        "retry_delay_seconds": 60,
    }
    if os.environ.get("SSOT_MCP_DISABLE_EMBED_CONCURRENCY_TAG", "").strip().lower() in (
        "1",
        "true",
        "yes",
        "on",
    ):
        return kwargs
    if not _embed_concurrency_tag_enabled():
        return kwargs
    tag = (os.environ.get("SSOT_MCP_EMBED_CONCURRENCY_TAG") or "ssot-mcp-embedding").strip()
    if tag:
        kwargs["tags"] = [tag]
    return kwargs


@task(**_task_embed_task_kwargs())
def task_embed(org: str, repo: str) -> int:
    """Embed chunk manifest into Chroma; ``SentenceTransformer`` is one singleton per worker process."""
    log = get_run_logger()
    log.info(f"task_embed torch: {describe_torch_embedding_environment()}")

    db = SessionLocal()
    try:
        row = repository_state.get_by_org_repo(db, org, repo)
        gp = (getattr(row, "git_provider", None) or "github") if row else "github"
        manifest = chunk_manifest_path(org, repo, git_provider=gp)
        embed_marker = semantic_dir(org, repo, git_provider=gp) / "embed_head.txt"
        head = git_head(repo_source_dir(org, repo, git_provider=gp))
        last = row.last_successful_step if row else None
        if (
            step_completed_through(last, WorkflowStep.embed)
            and manifest.is_file()
            and embed_marker.is_file()
            and head
            and embed_marker.read_text(encoding="utf-8").strip() == head
        ):
            log.info(f"skip embed (unchanged head) {org}/{repo}")
            return 0
        repository_state.mark_running(db, org, repo, WorkflowStep.embed)
    finally:
        db.close()

    if manifest.is_file():
        try:
            sz = manifest.stat().st_size
        except OSError:
            sz = -1
        log.info(f"embed: manifest {manifest} size_bytes={sz} head={(head or '')[:12] or '?'}")
    log.info(
        f"embed: {org}/{repo} (parse → encode → chroma; rough ETAs in following lines; tune SSOT_MCP_EMBED_ESTIMATE_*)"
    )
    t0 = time.perf_counter()
    n = embed_chunks_file(org, repo, manifest, git_provider=gp, run_logger=log)
    log.info(f"embed: finished {org}/{repo} in {time.perf_counter() - t0:.1f}s ({n} chunk vectors upserted)")
    if head:
        embed_marker.write_text(head, encoding="utf-8")
    db = SessionLocal()
    try:
        repository_state.mark_step_success(db, org, repo, WorkflowStep.embed)
    finally:
        db.close()
    return n

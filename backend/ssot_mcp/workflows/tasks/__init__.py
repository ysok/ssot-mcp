"""Prefect tasks for the ``process_repository`` pipeline."""

from ssot_mcp.workflows.tasks.chunk import task_chunk
from ssot_mcp.workflows.tasks.clone import task_clone
from ssot_mcp.workflows.tasks.cross_deps import task_cross_deps
from ssot_mcp.workflows.tasks.embed import task_embed
from ssot_mcp.workflows.tasks.index import task_index

__all__ = [
    "task_chunk",
    "task_clone",
    "task_cross_deps",
    "task_embed",
    "task_index",
]

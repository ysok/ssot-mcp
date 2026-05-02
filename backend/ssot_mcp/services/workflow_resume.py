from __future__ import annotations

from ssot_mcp.models.repository import WorkflowStep

_STEP_ORDER: dict[str, int] = {
    "": 0,
    WorkflowStep.queued.value: 0,
    WorkflowStep.clone.value: 1,
    WorkflowStep.chunk.value: 2,
    WorkflowStep.embed.value: 3,
    WorkflowStep.index.value: 4,
    WorkflowStep.cross_deps.value: 5,
    WorkflowStep.complete.value: 6,
}


def step_completed_through(last: str | None, step: WorkflowStep) -> bool:
    """True if `last_successful_step` records that `step` already finished."""
    key = (last or "").strip().lower()
    done_through = _STEP_ORDER.get(key, 0)
    return done_through >= _STEP_ORDER[step.value]

from ssot_mcp.models.repository import WorkflowStep
from ssot_mcp.services.workflow_resume import step_completed_through


def test_step_completed_through():
    assert not step_completed_through(None, WorkflowStep.clone)
    assert not step_completed_through("", WorkflowStep.clone)
    assert step_completed_through("clone", WorkflowStep.clone)
    assert not step_completed_through("clone", WorkflowStep.chunk)
    assert step_completed_through("chunk", WorkflowStep.chunk)
    assert step_completed_through("index", WorkflowStep.embed)
    assert not step_completed_through("index", WorkflowStep.cross_deps)
    assert step_completed_through("cross_deps", WorkflowStep.cross_deps)
    assert step_completed_through("cross_deps", WorkflowStep.index)

"""Prefect flow run naming (prefect_trigger.process_repository_flow_run_name)."""

from ssot_mcp.services.prefect_trigger import process_repository_flow_run_name


def test_short_name_opendatahub_notebooks() -> None:
    assert process_repository_flow_run_name("opendatahub-io", "notebooks") == "open_io_notebook"


def test_single_token_org() -> None:
    assert process_repository_flow_run_name("kubernetes", "notebooks") == "kubernetes_notebook"

"""Register the process_repository deployment against the Prefect server."""

from __future__ import annotations

import os
import sys
from pathlib import Path

# Repo root contains `backend/` with the `ssot_mcp` package
_ROOT = Path(__file__).resolve().parents[1]
_BACKEND = _ROOT / "backend"
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

from prefect.deployments.runner import EntrypointType, RunnerDeployment  # noqa: E402

from ssot_mcp.workflows.process_repository import process_repository  # noqa: E402


def main() -> None:
    pool = os.environ.get("PREFECT_WORK_POOL", "default")
    limit = int(os.environ.get("WORKFLOW_CONCURRENCY", "8"))
    # MODULE_PATH: worker imports `ssot_mcp.workflows.process_repository.process_repository` (not a .py file path).
    deployment = RunnerDeployment.from_flow(
        flow=process_repository,
        name="process-repository",
        work_pool_name=pool,
        tags=["ssot-mcp"],
        entrypoint_type=EntrypointType.MODULE_PATH,
    )
    ep = deployment.entrypoint or ""
    if ".py" in ep or ep.count(".") < 2:
        raise RuntimeError(
            f"Expected module-style entrypoint, got {ep!r}. "
            "Check Prefect version supports EntrypointType.MODULE_PATH."
        )
    print(
        f"Applying deployment process-repository entrypoint={ep!r} "
        f"(work pool concurrency is configured separately; target limit={limit})",
        flush=True,
    )
    deployment.apply()
    print("Applied deployment process-repository.", flush=True)


if __name__ == "__main__":
    main()

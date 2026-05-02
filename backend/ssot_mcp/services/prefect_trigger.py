from __future__ import annotations

import logging
import os
import re
from dataclasses import dataclass
from enum import Enum
from typing import Protocol
from uuid import UUID

from prefect.deployments import run_deployment
from prefect.exceptions import ObjectNotFound
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_fixed

from ssot_mcp.config import Settings, get_settings
from ssot_mcp.models.repository import WorkflowStatus
from ssot_mcp.paths import slug

_log = logging.getLogger(__name__)


def _prefect_flow_env_job_variables(s: Settings) -> dict[str, str]:
    """Env overrides merged into the Prefect flow subprocess (Process work pool).

    Tokens alone are not enough: ``clone_or_pull`` / ``https_clone_url`` read ``GITLAB_BASE_URL``,
    ``GITEA_BASE_URL``, Bitbucket fields, and SSL flags from ``get_settings()``. Without mirroring
    these from the API, workers default to e.g. ``gitlab.com`` and GitLab clones fail with HTTP 401.
    """
    pairs: list[tuple[str, str]] = [
        ("GITHUB_TOKEN", (s.github_token or "").strip()),
        ("GITLAB_TOKEN", (s.gitlab_token or "").strip()),
        ("HF_TOKEN", (s.hf_token or "").strip()),
        ("GITLAB_BASE_URL", (s.gitlab_base_url or "https://gitlab.com").strip()),
        ("GITLAB_SSL_VERIFY", "true" if s.gitlab_ssl_verify else "false"),
        ("GITEA_BASE_URL", (s.gitea_base_url or "https://codeberg.org").strip()),
        ("GITEA_TOKEN", (s.gitea_token or "").strip()),
        ("BITBUCKET_USERNAME", (s.bitbucket_username or "").strip()),
        ("BITBUCKET_TOKEN", (s.bitbucket_token or "").strip()),
        ("SSOT_MCP_CUSTOM_GIT_SOURCES", (s.ssot_mcp_custom_git_sources or "").strip()),
        ("SSOT_MCP_CUSTOM_GIT_TOKEN", (s.ssot_mcp_custom_git_token or "").strip()),
    ]
    return {f"env.{k}": v for k, v in pairs}


def _prefect_disabled() -> bool:
    v = (os.environ.get("SSOT_MCP_NO_PREFECT") or "").strip().lower()
    return v in ("1", "true", "yes", "on")


_REPO_RUN_NAME_MAX = 8
_ORG_HEAD_CHARS = 4
_ORG_SINGLE_MAX = 10


def _org_parts_for_run_name(org: str) -> list[str]:
    s = (org or "").strip().lower()
    raw = [p for p in re.split(r"[-_.\s/]+", s) if p]
    parts: list[str] = []
    for p in raw:
        q = re.sub(r"[^a-z0-9]", "", p)
        if q:
            parts.append(q)
    return parts


def _compact_org(org: str) -> str:
    """e.g. opendatahub-io → open_io; kubernetes → kubernetes (≤10)."""
    parts = _org_parts_for_run_name(org)
    if not parts:
        return "org"
    if len(parts) >= 2:
        head = parts[0][: max(1, _ORG_HEAD_CHARS)]
        tail = parts[-1]
        return f"{head}_{tail}"
    return parts[0][:_ORG_SINGLE_MAX]


def _compact_repo(repo: str) -> str:
    """Slug then cap length (notebooks → notebook with max 8)."""
    t = slug((repo or "").strip()).strip("_").lower()
    t = re.sub(r"_+", "_", t)
    if not t:
        return "repo"
    if len(t) > _REPO_RUN_NAME_MAX:
        t = t[:_REPO_RUN_NAME_MAX]
    return t


def process_repository_flow_run_name(org: str, repo: str) -> str:
    """Short Prefect flow run name, e.g. opendatahub-io + notebooks → open_io_notebook."""
    o, r = _compact_org(org), _compact_repo(repo)
    name = f"{o}_{r}" if o and r else (o or r or "repository")
    if len(name) > 240:
        name = name[:240].rstrip("_-")
    return name


class FlowTrigger(Protocol):
    async def trigger_process_repository(self, org: str, repo: str) -> str: ...


class StartupResumeAction(str, Enum):
    """What the API should do on startup for one incomplete repository row."""

    TRIGGER_NEW = "trigger_new"
    SKIP_IN_FLIGHT = "skip_in_flight"
    SYNC_COMPLETED = "sync_completed"
    SYNC_FAILED = "sync_failed"


@dataclass(frozen=True)
class StartupResumeResult:
    action: StartupResumeAction
    prefect_summary: str | None = None


async def startup_resume_decision(status: WorkflowStatus, flow_run_id: str | None) -> StartupResumeResult:
    """Decide whether to call ``run_deployment`` again after API restart.

    Previously we re-triggered every row in ``running``, which duplicated Prefect flow runs for
    long-running repos (e.g. chunk) whenever the API container restarted. We only schedule a new run
    when there is no stored id, Prefect has no record of the run, or the stored run reached a
    terminal state (then we reconcile SQLite instead of stacking more runs).
    """
    if status not in (WorkflowStatus.pending, WorkflowStatus.running):
        return StartupResumeResult(StartupResumeAction.SKIP_IN_FLIGHT)

    fid = (flow_run_id or "").strip()
    if not fid or fid.lower() == "noop":
        return StartupResumeResult(StartupResumeAction.TRIGGER_NEW)

    if _prefect_disabled():
        return StartupResumeResult(StartupResumeAction.TRIGGER_NEW)

    try:
        uid = UUID(fid)
    except ValueError:
        _log.warning("startup resume: invalid flow_run_id %r — will schedule a new run", flow_run_id)
        return StartupResumeResult(StartupResumeAction.TRIGGER_NEW)

    from prefect.client.orchestration import get_client
    from prefect.client.schemas.objects import StateType

    try:
        async with get_client() as client:
            fr = await client.read_flow_run(flow_run_id=uid)
    except ObjectNotFound:
        _log.info("startup resume: flow run %s not in Prefect — scheduling a new run", fid)
        return StartupResumeResult(StartupResumeAction.TRIGGER_NEW)
    except Exception as exc:  # noqa: BLE001
        _log.warning(
            "startup resume: could not read flow run %s (%s) — skipping new deployment to avoid duplicates",
            fid,
            exc,
        )
        return StartupResumeResult(StartupResumeAction.SKIP_IN_FLIGHT)

    st = fr.state.type if fr.state else None
    if st is None:
        _log.warning("startup resume: flow run %s has no state — skipping new deployment", fid)
        return StartupResumeResult(StartupResumeAction.SKIP_IN_FLIGHT)

    if st in (
        StateType.RUNNING,
        StateType.PENDING,
        StateType.SCHEDULED,
        StateType.PAUSED,
        StateType.CANCELLING,
    ):
        _log.info("startup resume: flow run %s still active (%s) — not scheduling another", fid, st.value)
        return StartupResumeResult(StartupResumeAction.SKIP_IN_FLIGHT)

    if st == StateType.COMPLETED:
        msg = None
        if fr.state is not None:
            m = getattr(fr.state, "message", None)
            if m is not None and str(m).strip():
                msg = str(m).strip()[:8000]
        return StartupResumeResult(StartupResumeAction.SYNC_COMPLETED, prefect_summary=msg)

    parts: list[str] = [st.value]
    if fr.state is not None:
        m = getattr(fr.state, "message", None)
        if m is not None and str(m).strip():
            parts.append(str(m).strip())
    summary = (" | ".join(parts))[:8000]
    _log.info("startup resume: flow run %s terminal (%s) — reconciling DB, no new deployment", fid, st.value)
    return StartupResumeResult(StartupResumeAction.SYNC_FAILED, prefect_summary=summary)


class PrefectDeploymentTrigger:
    def __init__(self, deployment_name: str | None = None) -> None:
        self.deployment_name = deployment_name or os.environ.get(
            "PREFECT_DEPLOYMENT_NAME",
            "process_repository/process-repository",
        )

    @retry(
        retry=retry_if_exception_type(ObjectNotFound),
        stop=stop_after_attempt(20),
        wait=wait_fixed(2),
        reraise=True,
    )
    async def trigger_process_repository(self, org: str, repo: str) -> str:
        # Worker registers the deployment after the API container starts; brief 404 until then.
        # Process work pool: dot-delimited overrides merge into the flow subprocess env (Prefect 2.x).
        s = get_settings()
        job_variables = _prefect_flow_env_job_variables(s)
        fr = await run_deployment.aio(
            name=self.deployment_name,
            parameters={"org": org, "repo": repo},
            flow_run_name=process_repository_flow_run_name(org, repo),
            timeout=0,
            job_variables=job_variables,
        )
        return str(fr.id)


class NoopTrigger:
    async def trigger_process_repository(self, org: str, repo: str) -> str:
        return "noop"


async def cancel_repository_flow_run(flow_run_id: str | None) -> None:
    """Ask Prefect to cancel a flow run (best-effort). Call before deleting on-disk data.

    Uses the same mechanism as ``prefect flow-run cancel``: ``set_flow_run_state`` → CANCELLING.
    If the run is already finished or unknown, errors are logged and ignored so delete can proceed.
    """
    if not flow_run_id:
        return
    rid = flow_run_id.strip()
    if not rid or rid.lower() == "noop":
        return
    if _prefect_disabled():
        return
    try:
        uid = UUID(rid)
    except ValueError:
        _log.warning(f"skip prefect cancel: invalid flow_run_id {flow_run_id!r}")
        return

    from prefect.client.orchestration import get_client
    from prefect.client.schemas.objects import StateType
    from prefect.client.schemas.responses import SetStateStatus
    from prefect.states import State

    try:
        async with get_client() as client:
            cancelling = State(type=StateType.CANCELLING)
            result = await client.set_flow_run_state(flow_run_id=uid, state=cancelling)
    except ObjectNotFound:
        _log.info(f"prefect cancel: flow run {rid} not found (already finished)")
        return
    except Exception as exc:  # noqa: BLE001
        _log.warning(f"prefect cancel: request failed for {rid}: {exc}")
        return

    if result.status == SetStateStatus.ABORT:
        reason = getattr(getattr(result, "details", None), "reason", None) or getattr(
            result, "details", None
        )
        _log.warning(f"prefect cancel: flow run {rid} not scheduled (abort); reason={reason}")
    else:
        _log.info(f"prefect cancel: scheduled cancellation for flow run {rid}")


def get_trigger() -> FlowTrigger:
    if _prefect_disabled():
        return NoopTrigger()
    return PrefectDeploymentTrigger()

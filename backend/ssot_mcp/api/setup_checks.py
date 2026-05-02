"""Post-login checklist: required vs recommended environment for ssot-mcp."""

from __future__ import annotations

from typing import Any, Literal

from ssot_mcp.config import Settings

Severity = Literal["required", "warning"]


def build_setup_status(settings: Settings) -> dict[str, Any]:
    """
    Return structured checks for the dashboard after login.

    *required* — core paths / DB / Prefect wiring expected for normal operation.
    *warning* — optional but commonly needed (e.g. GitHub import).
    """
    checks: list[dict[str, Any]] = []

    def add(
        check_id: str,
        ok: bool,
        *,
        severity: Severity,
        title: str,
        detail: str,
        env_var: str | None = None,
    ) -> None:
        checks.append(
            {
                "id": check_id,
                "ok": ok,
                "severity": severity,
                "title": title,
                "detail": detail,
                "env_var": env_var,
            }
        )

    du = (settings.database_url or "").strip()
    add(
        "database_url",
        bool(du),
        severity="required",
        title="Database URL",
        detail="Use a SQLAlchemy URL (for example sqlite:////data/app/ssot_mcp.db or postgres://user:pass@host/dbname).",
        env_var="DATABASE_URL",
    )

    dr = (settings.data_root or "").strip()
    add(
        "data_root",
        bool(dr),
        severity="required",
        title="Data root",
        detail="Must be a writable directory for repository checkouts, chunk manifests, and Zoekt indexes.",
        env_var="DATA_ROOT",
    )

    cp = (settings.chroma_path or "").strip()
    add(
        "chroma_path",
        bool(cp),
        severity="required",
        title="Chroma path",
        detail="Directory used for semantic-search embedding storage (ChromaDB).",
        env_var="CHROMA_PATH",
    )

    pa = (settings.prefect_api_url or "").strip()
    add(
        "prefect_api_url",
        bool(pa),
        severity="required",
        title="Prefect API URL",
        detail="Base URL of the Prefect 2 API (for example http://prefect:4200/api) so the dashboard can trigger flow runs.",
        env_var="PREFECT_API_URL",
    )

    pd = (settings.prefect_deployment_name or "").strip()
    add(
        "prefect_deployment_name",
        bool(pd) and "/" in pd,
        severity="required",
        title="Prefect deployment name",
        detail='Use the form "flow_name/deployment_name" (default: process_repository/process-repository).',
        env_var="PREFECT_DEPLOYMENT_NAME",
    )

    gh = (settings.github_token or "").strip()
    gl = (settings.gitlab_token or "").strip()
    git_ok = bool(gh) or bool(gl)
    add(
        "git_import_token",
        git_ok,
        severity="required",
        title="Git import token",
        detail="Set GITHUB_TOKEN for GitHub imports/clones and/or GITLAB_TOKEN for GitLab. At least one is required.",
        env_var=None,
    )

    hf = (settings.hf_token or "").strip()
    add(
        "hf_token",
        bool(hf),
        severity="required",
        title="Hugging Face token",
        detail="Required to download the embedding model (BGE) reliably; set HF_TOKEN in .env or via Settings.",
        env_var="HF_TOKEN",
    )

    required_ok = all(c["ok"] for c in checks if c["severity"] == "required")
    any_warnings = any(not c["ok"] for c in checks if c["severity"] == "warning")
    core_tokens_ok = git_ok and bool(hf)

    return {
        "checks": checks,
        "all_required_ok": required_ok,
        "any_warnings": any_warnings,
        "core_tokens_ok": core_tokens_ok,
    }

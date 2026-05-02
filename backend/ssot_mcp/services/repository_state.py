from __future__ import annotations

from datetime import datetime, timezone

from typing import Any

from sqlalchemy import and_, func, literal, or_, select, true
from sqlalchemy.orm import Session

from ssot_mcp.models.repository import Repository, WorkflowStatus, WorkflowStep
from ssot_mcp.services.git_providers import normalize_provider


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def get_by_org_repo(db: Session, org: str, name: str) -> Repository | None:
    return db.execute(select(Repository).where(Repository.org == org, Repository.name == name)).scalar_one_or_none()


def registered_org_repo_provider_keys(db: Session) -> set[tuple[str, str, str]]:
    """Set of ``(org, name, git_provider)`` for all rows (provider normalized)."""
    rows = db.execute(select(Repository.org, Repository.name, Repository.git_provider)).all()
    return {(o, n, normalize_provider(gp)) for o, n, gp in rows}


def upsert_pending(db: Session, org: str, name: str, *, git_provider: str = "github") -> Repository:
    row = get_by_org_repo(db, org, name)
    gp = normalize_provider(git_provider)
    if row is None:
        row = Repository(org=org, name=name, git_provider=gp)
        db.add(row)
    else:
        row.git_provider = gp
    now = _utcnow()
    row.status = WorkflowStatus.pending
    row.current_step = WorkflowStep.queued
    row.last_successful_step = None
    row.flow_run_id = None
    row.workflow_started_at = None
    row.queued_at = now
    row.error_code = None
    row.error_message = None
    row.error_detail = None
    row.updated_at = now
    db.commit()
    db.refresh(row)
    return row


def mark_running(db: Session, org: str, name: str, step: WorkflowStep) -> None:
    row = get_by_org_repo(db, org, name)
    if row is None:
        return
    now = _utcnow()
    if row.workflow_started_at is None:
        row.workflow_started_at = now
    row.status = WorkflowStatus.running
    row.current_step = step
    row.updated_at = now
    db.commit()


def mark_step_success(db: Session, org: str, name: str, completed: WorkflowStep) -> None:
    row = get_by_org_repo(db, org, name)
    if row is None:
        return
    row.last_successful_step = completed.value
    row.updated_at = _utcnow()
    db.commit()


def mark_completed(db: Session, org: str, name: str) -> None:
    row = get_by_org_repo(db, org, name)
    if row is None:
        return
    row.status = WorkflowStatus.completed
    row.current_step = WorkflowStep.complete
    row.error_code = None
    row.error_message = None
    row.error_detail = None
    row.updated_at = _utcnow()
    db.commit()


def mark_failed(
    db: Session,
    org: str,
    name: str,
    *,
    step: WorkflowStep,
    code: str,
    message: str,
    detail: str | None = None,
) -> None:
    row = get_by_org_repo(db, org, name)
    if row is None:
        return
    row.status = WorkflowStatus.failed
    row.current_step = step
    row.error_code = code[:64]
    row.error_message = (message or "")[:8000]
    row.error_detail = (detail or "")[:16000] if detail else None
    row.updated_at = _utcnow()
    db.commit()


def normalize_repo_search_query(raw: str | None) -> str:
    """Lowercase needle for org / repo / URL-style matches (strips common GitHub URL prefixes)."""
    if raw is None or not str(raw).strip():
        return ""
    s = str(raw).strip().lower()
    for prefix in ("https://", "http://"):
        if s.startswith(prefix):
            s = s[len(prefix) :]
    if s.startswith("www."):
        s = s[4:]
    if "github.com/" in s:
        s = s.split("github.com/", 1)[1]
    if "gitlab.com/" in s:
        s = s.split("gitlab.com/", 1)[1]
    return s.strip().strip("/").removesuffix(".git")


def _escape_sql_like_pattern(s: str) -> str:
    r"""Escape ``\``, ``%``, ``_`` for LIKE … ESCAPE '\\' (underscore is literal in GitHub repo names)."""
    out: list[str] = []
    for c in s:
        if c == "\\":
            out.append("\\\\")
        elif c == "%":
            out.append("\\%")
        elif c == "_":
            out.append("\\_")
        else:
            out.append(c)
    return "".join(out)


def _search_filter_clause(normalized_needle: str) -> Any:
    """Match org, repo name, org/repo slug, optional source_*, and canonical provider URLs."""
    raw = (normalized_needle or "").strip()[:256]
    if not raw:
        return true()
    n = _escape_sql_like_pattern(raw.lower())
    if not n:
        return true()
    like = f"%{n}%"
    esc = "\\"
    org_l = func.lower(Repository.org)
    name_l = func.lower(Repository.name)
    so_l = func.lower(func.coalesce(Repository.source_org, ""))
    sr_l = func.lower(func.coalesce(Repository.source_repo, ""))
    # Use SQL string concat compatible with SQLite (`||`), not func.concat (CONCAT() missing on older SQLite).
    slug = func.lower(Repository.org + literal("/") + Repository.name)
    src_slug = func.lower(
        func.coalesce(Repository.source_org, Repository.org)
        + literal("/")
        + func.coalesce(Repository.source_repo, Repository.name)
    )
    canon = func.lower(literal("https://github.com/") + Repository.org + literal("/") + Repository.name)
    src_canon = func.lower(
        literal("https://github.com/")
        + func.coalesce(Repository.source_org, Repository.org)
        + literal("/")
        + func.coalesce(Repository.source_repo, Repository.name)
    )
    gl_canon = func.lower(literal("https://gitlab.com/") + Repository.org + literal("/") + Repository.name)
    gl_src = func.lower(
        literal("https://gitlab.com/")
        + func.coalesce(Repository.source_org, Repository.org)
        + literal("/")
        + func.coalesce(Repository.source_repo, Repository.name)
    )
    return or_(
        org_l.like(like, escape=esc),
        name_l.like(like, escape=esc),
        so_l.like(like, escape=esc),
        sr_l.like(like, escape=esc),
        slug.like(like, escape=esc),
        src_slug.like(like, escape=esc),
        canon.like(like, escape=esc),
        src_canon.like(like, escape=esc),
        gl_canon.like(like, escape=esc),
        gl_src.like(like, escape=esc),
    )


def _repository_page(
    db: Session,
    *,
    page: int,
    page_size: int,
    search: str | None,
    extra_where: Any | None,
    order_by: tuple[Any, ...],
) -> tuple[list[Repository], int]:
    n = normalize_repo_search_query(search)
    filt = _search_filter_clause(n)
    where_clause = filt if extra_where is None else and_(extra_where, filt)
    total = int(db.execute(select(func.count(Repository.id)).where(where_clause)).scalar_one())
    offset = max(0, (max(1, page) - 1) * page_size)
    rows = list(
        db.execute(
            select(Repository)
            .where(where_clause)
            .order_by(*order_by)
            .offset(offset)
            .limit(page_size)
        ).scalars()
    )
    return rows, total


def list_all_page(db: Session, page: int, page_size: int, *, search: str | None = None) -> tuple[list[Repository], int]:
    """All repositories, newest first (created_at desc), then org/name for stable ordering."""
    return _repository_page(
        db,
        page=page,
        page_size=page_size,
        search=search,
        extra_where=None,
        order_by=(
            Repository.created_at.desc(),
            Repository.org.asc(),
            Repository.name.asc(),
        ),
    )


def list_org_page(
    db: Session, org: str, page: int, page_size: int, *, search: str | None = None
) -> tuple[list[Repository], int]:
    """Repositories for one org with pagination; newest first (created_at desc), then name."""
    return _repository_page(
        db,
        page=page,
        page_size=page_size,
        search=search,
        extra_where=Repository.org == org,
        order_by=(Repository.created_at.desc(), Repository.name.asc()),
    )


def list_orgs(db: Session) -> list[str]:
    return list(db.execute(select(Repository.org).distinct().order_by(Repository.org)).scalars())


def list_incomplete(db: Session) -> list[Repository]:
    q = select(Repository).where(Repository.status.in_((WorkflowStatus.pending, WorkflowStatus.running)))
    return list(db.execute(q).scalars())


def reset_for_retry(db: Session, org: str, name: str) -> Repository | None:
    row = get_by_org_repo(db, org, name)
    if row is None:
        return None
    now = _utcnow()
    row.status = WorkflowStatus.pending
    row.current_step = WorkflowStep.queued
    row.last_successful_step = None
    row.error_code = None
    row.error_message = None
    row.error_detail = None
    row.flow_run_id = None
    row.workflow_started_at = None
    row.queued_at = now
    row.updated_at = now
    db.commit()
    db.refresh(row)
    return row


def delete_row(db: Session, org: str, name: str) -> bool:
    row = get_by_org_repo(db, org, name)
    if row is None:
        return False
    db.delete(row)
    db.commit()
    return True


def patch_sources(
    db: Session,
    org: str,
    name: str,
    *,
    source_org: str | None,
    source_repo: str | None,
    only_source_org: bool,
    only_source_repo: bool,
) -> Repository | None:
    row = get_by_org_repo(db, org, name)
    if row is None:
        return None
    if only_source_org:
        row.source_org = source_org
    if only_source_repo:
        row.source_repo = source_repo
    row.updated_at = _utcnow()
    db.commit()
    db.refresh(row)
    return row


def set_flow_run_id(db: Session, org: str, name: str, flow_run_id: str | None) -> None:
    row = get_by_org_repo(db, org, name)
    if row is None:
        return
    row.flow_run_id = flow_run_id
    row.updated_at = _utcnow()
    db.commit()

from __future__ import annotations

import time
from datetime import timedelta

from ssot_mcp.models.db import SessionLocal, init_db
from ssot_mcp.models.repository import WorkflowStatus, WorkflowStep
from ssot_mcp.services import repository_state


def test_upsert_and_retry(tmp_data_root):
    init_db()
    db = SessionLocal()
    try:
        r = repository_state.upsert_pending(db, "o", "r1")
        assert r.org == "o" and r.name == "r1"
        repository_state.mark_running(db, "o", "r1", WorkflowStep.clone)
        row_run = repository_state.get_by_org_repo(db, "o", "r1")
        assert row_run and row_run.workflow_started_at is not None
        repository_state.mark_running(db, "o", "r1", WorkflowStep.chunk)
        row_run2 = repository_state.get_by_org_repo(db, "o", "r1")
        assert row_run2 and row_run2.workflow_started_at == row_run.workflow_started_at
        repository_state.mark_step_success(db, "o", "r1", WorkflowStep.clone)
        repository_state.set_flow_run_id(db, "o", "r1", "run-1")
        row = repository_state.get_by_org_repo(db, "o", "r1")
        assert row and row.last_successful_step == "clone"
        q_before = row.queued_at
        time.sleep(0.05)
        repository_state.reset_for_retry(db, "o", "r1")
        row2 = repository_state.get_by_org_repo(db, "o", "r1")
        assert row2 and row2.status == WorkflowStatus.pending
        assert row2.last_successful_step is None
        assert row2.flow_run_id is None
        assert row2.workflow_started_at is None
        assert row2.queued_at is not None and row2.queued_at > q_before
    finally:
        db.close()


def test_upsert_pending_clears_resume_state(tmp_data_root):
    """Re-queue via import-org must not keep old last_successful_step (would skip Prefect tasks)."""
    init_db()
    db = SessionLocal()
    try:
        repository_state.upsert_pending(db, "x", "y")
        repository_state.mark_step_success(db, "x", "y", WorkflowStep.chunk)
        repository_state.set_flow_run_id(db, "x", "y", "flow-9")
        first = repository_state.get_by_org_repo(db, "x", "y")
        assert first and first.queued_at is not None
        q0 = first.queued_at
        time.sleep(0.05)
        again = repository_state.upsert_pending(db, "x", "y")
        assert again.last_successful_step is None
        assert again.flow_run_id is None
        assert again.status == WorkflowStatus.pending
        assert again.workflow_started_at is None
        assert again.queued_at > q0
    finally:
        db.close()


def test_list_all_page_search_matches_underscore_repo_name(tmp_data_root):
    """LIKE must treat ``_`` as literal in the user's query (UI / WS search)."""
    init_db()
    db = SessionLocal()
    try:
        repository_state.upsert_pending(db, "acme", "foo_bar")
        repository_state.upsert_pending(db, "acme", "foobaz")
        rows, total = repository_state.list_all_page(db, 1, 50, search="foo_bar")
        assert total == 1
        assert len(rows) == 1
        assert rows[0].name == "foo_bar"
    finally:
        db.close()


def test_list_all_page_newest_created_first(tmp_data_root):
    """Dashboard page 1 lists most recently created rows first (import UX)."""
    init_db()
    db = SessionLocal()
    try:
        repository_state.upsert_pending(db, "acme", "older")
        repository_state.upsert_pending(db, "acme", "newer")
        old = repository_state.get_by_org_repo(db, "acme", "older")
        assert old is not None
        old.created_at = old.created_at - timedelta(days=1)
        db.commit()
        rows, total = repository_state.list_all_page(db, 1, 50)
        assert total >= 2
        names = [r.name for r in rows[:2]]
        assert names[0] == "newer"
        assert names[1] == "older"
    finally:
        db.close()


def test_list_all_page_search_percent_in_repo_name(tmp_data_root):
    init_db()
    db = SessionLocal()
    try:
        repository_state.upsert_pending(db, "o", "p%t")
        rows, total = repository_state.list_all_page(db, 1, 50, search="p%t")
        assert total == 1
        assert rows[0].name == "p%t"
    finally:
        db.close()


def test_delete_then_upsert_is_clean_run(tmp_data_root):
    """Delete removes row; upsert_pending creates a fresh row (same as UI delete + import-org for one name)."""
    init_db()
    db = SessionLocal()
    try:
        repository_state.upsert_pending(db, "acme", "svc")
        repository_state.mark_step_success(db, "acme", "svc", WorkflowStep.clone)
        row = repository_state.get_by_org_repo(db, "acme", "svc")
        assert row and row.last_successful_step == "clone"
        repository_state.delete_row(db, "acme", "svc")
        assert repository_state.get_by_org_repo(db, "acme", "svc") is None
        row2 = repository_state.upsert_pending(db, "acme", "svc")
        assert row2.last_successful_step is None
        assert row2.flow_run_id is None
        assert row2.status == WorkflowStatus.pending
    finally:
        db.close()

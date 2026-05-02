from __future__ import annotations

import enum
from datetime import datetime, timezone

from sqlalchemy import DateTime, String, Text, UniqueConstraint
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column

from ssot_mcp.models.db import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class WorkflowStatus(str, enum.Enum):
    pending = "pending"
    running = "running"
    completed = "completed"
    failed = "failed"


class WorkflowStep(str, enum.Enum):
    queued = "queued"
    clone = "clone"
    chunk = "chunk"
    embed = "embed"
    index = "index"
    cross_deps = "cross_deps"
    complete = "complete"


class Repository(Base):
    __tablename__ = "repositories"
    __table_args__ = (UniqueConstraint("org", "name", name="uq_org_repo"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    org: Mapped[str] = mapped_column(String(256), index=True)
    name: Mapped[str] = mapped_column(String(256), index=True)
    status: Mapped[WorkflowStatus] = mapped_column(
        SAEnum(
            WorkflowStatus,
            native_enum=False,
            values_callable=lambda x: [e.value for e in x],
        ),
        default=WorkflowStatus.pending,
    )
    current_step: Mapped[WorkflowStep] = mapped_column(
        SAEnum(
            WorkflowStep,
            native_enum=False,
            values_callable=lambda x: [e.value for e in x],
        ),
        default=WorkflowStep.queued,
    )
    last_successful_step: Mapped[str | None] = mapped_column(String(32), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    flow_run_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source_org: Mapped[str | None] = mapped_column(String(256), nullable=True)
    source_repo: Mapped[str | None] = mapped_column(String(256), nullable=True)
    #: ``github``, ``gitlab``, or a custom slug from ``SSOT_MCP_CUSTOM_GIT_SOURCES`` — paths + clone URLs.
    git_provider: Mapped[str] = mapped_column(String(64), default="github")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    #: Start of the current queue attempt (import, re-import, or retry); used for "queued time" in the UI.
    queued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    #: First transition into ``running`` (typically clone); used for queued vs pipeline wall time in the UI.
    workflow_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

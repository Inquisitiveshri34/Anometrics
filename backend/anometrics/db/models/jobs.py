"""Job runs."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, Text, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from anometrics.db.base import Base


def _counter() -> Mapped[int]:
    return mapped_column(Integer, nullable=False, server_default=text("0"))


class JobRun(Base):
    __tablename__ = "job_runs"
    __table_args__ = (
        CheckConstraint(
            "job_type IN ('pipeline','ingest','detect','notify','backfill','evaluate')",
            name="job_type",
        ),
        CheckConstraint("trigger IN ('schedule','manual','api')", name="trigger"),
        CheckConstraint(
            "status IN ('running','succeeded','partial','failed','skipped_locked')",
            name="status",
        ),
        Index("ix_job_runs_job_type_started_at", "job_type", text("started_at DESC")),
        Index("ix_job_runs_account_id_started_at", "account_id", text("started_at DESC")),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    parent_run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("job_runs.id", ondelete="CASCADE")
    )
    job_type: Mapped[str] = mapped_column(Text, nullable=False)
    trigger: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'manual'"))
    source: Mapped[str | None] = mapped_column(Text)
    account_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="SET NULL")
    )
    range_start: Mapped[date | None] = mapped_column(Date)
    range_end: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rows_read: Mapped[int] = _counter()
    rows_upserted: Mapped[int] = _counter()
    rows_filled: Mapped[int] = _counter()
    anomalies_created: Mapped[int] = _counter()
    anomalies_retracted: Mapped[int] = _counter()
    alerts_created: Mapped[int] = _counter()
    notifications_sent: Mapped[int] = _counter()
    notifications_failed: Mapped[int] = _counter()
    error_code: Mapped[str | None] = mapped_column(Text)
    error_message: Mapped[str | None] = mapped_column(Text)
    details: Mapped[dict[str, Any] | None] = mapped_column(JSONB)

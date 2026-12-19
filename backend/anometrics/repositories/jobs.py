"""Run records: parent/child `job_runs`."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import text
from sqlalchemy.orm import Session


def create_run(
    session: Session,
    *,
    job_type: str,
    trigger: str,
    started_at: datetime,
    source: str | None = None,
    parent_run_id: uuid.UUID | None = None,
    account_id: uuid.UUID | None = None,
    range_start: date | None = None,
    range_end: date | None = None,
) -> uuid.UUID:
    run_id = session.execute(
        text(
            "INSERT INTO job_runs (job_type, trigger, source, parent_run_id, account_id, "
            "  range_start, range_end, status, started_at) "
            "VALUES (:job_type, :trigger, :source, :parent, :account, :rs, :re, 'running', :at) "
            "RETURNING id"
        ),
        {
            "job_type": job_type,
            "trigger": trigger,
            "source": source,
            "parent": parent_run_id,
            "account": account_id,
            "rs": range_start,
            "re": range_end,
            "at": started_at,
        },
    ).scalar_one()
    assert isinstance(run_id, uuid.UUID)
    return run_id


def set_range(session: Session, run_id: uuid.UUID, start: date, end: date) -> None:
    session.execute(
        text("UPDATE job_runs SET range_start = :s, range_end = :e WHERE id = :id"),
        {"s": start, "e": end, "id": run_id},
    )


def finish_run(
    session: Session,
    run_id: uuid.UUID,
    *,
    status: str,
    finished_at: datetime,
    rows_read: int = 0,
    rows_upserted: int = 0,
    rows_filled: int = 0,
    error_code: str | None = None,
    error_message: str | None = None,
) -> None:
    session.execute(
        text(
            "UPDATE job_runs SET status = :status, finished_at = :at, rows_read = :rr, "
            "  rows_upserted = :ru, rows_filled = :rf, error_code = :ec, error_message = :em "
            "WHERE id = :id"
        ),
        {
            "status": status,
            "at": finished_at,
            "rr": rows_read,
            "ru": rows_upserted,
            "rf": rows_filled,
            "ec": error_code,
            "em": error_message,
            "id": run_id,
        },
    )

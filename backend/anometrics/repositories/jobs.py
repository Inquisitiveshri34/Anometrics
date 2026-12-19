"""Run records: parent/child `job_runs`."""

from __future__ import annotations

import json
import uuid
from datetime import date, datetime
from typing import Any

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
    anomalies_created: int = 0,
    anomalies_retracted: int = 0,
    alerts_created: int = 0,
    notifications_sent: int = 0,
    notifications_failed: int = 0,
    error_code: str | None = None,
    error_message: str | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    session.execute(
        text(
            "UPDATE job_runs SET status = :status, finished_at = :at, rows_read = :rr, "
            "  rows_upserted = :ru, rows_filled = :rf, anomalies_created = :ac, "
            "  anomalies_retracted = :ar, alerts_created = :al, notifications_sent = :ns, "
            "  notifications_failed = :nf, error_code = :ec, error_message = :em, "
            "  details = CAST(:details AS jsonb) "
            "WHERE id = :id"
        ),
        {
            "status": status,
            "at": finished_at,
            "rr": rows_read,
            "ru": rows_upserted,
            "rf": rows_filled,
            "ac": anomalies_created,
            "ar": anomalies_retracted,
            "al": alerts_created,
            "ns": notifications_sent,
            "nf": notifications_failed,
            "ec": error_code,
            "em": error_message,
            "details": None if details is None else json.dumps(details),
            "id": run_id,
        },
    )

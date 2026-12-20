"""Run records: parent/child `job_runs`."""

from __future__ import annotations

import json
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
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


# -- reads for the status page and the job list ----------------------------------------------------

PARENT_TYPES = ("pipeline", "ingest")

_COLUMNS = (
    "r.id, r.parent_run_id, r.job_type, r.trigger, r.source, r.account_id, a.name AS account_name, "
    "r.range_start, r.range_end, r.status, r.started_at, r.finished_at, r.rows_read, "
    "r.rows_upserted, r.rows_filled, r.anomalies_created, r.anomalies_retracted, "
    "r.alerts_created, r.notifications_sent, r.notifications_failed, r.error_code, "
    "r.error_message, r.details"
)


@dataclass(frozen=True, slots=True)
class RunRow:
    id: uuid.UUID
    parent_run_id: uuid.UUID | None
    job_type: str
    trigger: str
    source: str | None
    account_id: uuid.UUID | None
    account_name: str | None
    range_start: date | None
    range_end: date | None
    status: str
    started_at: datetime
    finished_at: datetime | None
    rows_read: int
    rows_upserted: int
    rows_filled: int
    anomalies_created: int
    anomalies_retracted: int
    alerts_created: int
    notifications_sent: int
    notifications_failed: int
    error_code: str | None
    error_message: str | None
    details: dict[str, Any] | None


@dataclass(frozen=True, slots=True)
class LatestParent:
    id: uuid.UUID
    status: str
    error_code: str | None
    started_at: datetime
    finished_at: datetime | None


def latest_parent_run(session: Session) -> LatestParent | None:
    """The most recent top-level `pipeline` or `ingest` run: what the stale rule looks at."""
    row = session.execute(
        text(
            "SELECT id, status, error_code, started_at, finished_at FROM job_runs "
            "WHERE parent_run_id IS NULL AND job_type IN ('pipeline', 'ingest') "
            "ORDER BY started_at DESC LIMIT 1"
        )
    ).first()
    return None if row is None else LatestParent(*row)


def last_success_at(session: Session) -> datetime | None:
    value = session.execute(
        text(
            "SELECT max(finished_at) FROM job_runs WHERE parent_run_id IS NULL "
            "AND job_type IN ('pipeline', 'ingest') AND status = 'succeeded'"
        )
    ).scalar()
    return value if isinstance(value, datetime) else None


# A top-level run is visible when one of the accounts it touched (at any depth) is in the
# caller's scope, or when it touched no account at all (a run that failed before reaching any).
_VISIBLE_ROOTS = """
WITH RECURSIVE tree AS (
    SELECT id AS root_id, id, account_id FROM job_runs
    WHERE parent_run_id IS NULL
      AND (CAST(:job_type AS text) IS NULL OR job_type = :job_type)
      AND (CAST(:status AS text) IS NULL OR status = :status)
  UNION ALL
    SELECT t.root_id, c.id, c.account_id FROM job_runs c JOIN tree t ON c.parent_run_id = t.id
), visible AS (
    SELECT root_id FROM tree GROUP BY root_id
    HAVING coalesce(bool_or(account_id = ANY(CAST(:scope AS uuid[]))), false)
        OR NOT bool_or(account_id IS NOT NULL)
)
"""


def list_parent_runs(
    session: Session,
    scope: Sequence[uuid.UUID],
    *,
    job_type: str | None,
    status: str | None,
    limit: int,
    offset: int,
) -> tuple[list[RunRow], int]:
    params: dict[str, Any] = {
        "scope": list(scope),
        "job_type": job_type,
        "status": status,
        "limit": limit,
        "offset": offset,
    }
    total = session.execute(text(_VISIBLE_ROOTS + "SELECT count(*) FROM visible"), params).scalar()
    rows = session.execute(
        text(
            _VISIBLE_ROOTS
            + f"SELECT {_COLUMNS} FROM job_runs r JOIN visible v ON v.root_id = r.id "
            "LEFT JOIN accounts a ON a.id = r.account_id "
            "ORDER BY r.started_at DESC, r.id LIMIT :limit OFFSET :offset"
        ),
        params,
    ).all()
    return [RunRow(*row) for row in rows], int(total or 0)


def get_visible_run(
    session: Session, scope: Sequence[uuid.UUID], run_id: uuid.UUID
) -> RunRow | None:
    """The run, unless it exists only for accounts outside `scope`."""
    row = session.execute(
        text(
            """
WITH RECURSIVE tree AS (
    SELECT id, account_id FROM job_runs WHERE id = :id
  UNION ALL
    SELECT c.id, c.account_id FROM job_runs c JOIN tree t ON c.parent_run_id = t.id
)
SELECT """
            + _COLUMNS
            + """ FROM job_runs r LEFT JOIN accounts a ON a.id = r.account_id
WHERE r.id = :id AND (
    EXISTS (SELECT 1 FROM tree WHERE account_id = ANY(CAST(:scope AS uuid[])))
    OR NOT EXISTS (SELECT 1 FROM tree WHERE account_id IS NOT NULL))
"""
        ),
        {"id": run_id, "scope": list(scope)},
    ).first()
    return None if row is None else RunRow(*row)


def list_descendants(
    session: Session, scope: Sequence[uuid.UUID], run_id: uuid.UUID
) -> list[RunRow]:
    """Every run below `run_id`, oldest first, without those of accounts outside `scope`."""
    rows = session.execute(
        text(
            """
WITH RECURSIVE tree AS (
    SELECT id FROM job_runs WHERE parent_run_id = :id
  UNION ALL
    SELECT c.id FROM job_runs c JOIN tree t ON c.parent_run_id = t.id
)
SELECT """
            + _COLUMNS
            + """ FROM job_runs r JOIN tree t ON t.id = r.id
LEFT JOIN accounts a ON a.id = r.account_id
WHERE r.account_id IS NULL OR r.account_id = ANY(CAST(:scope AS uuid[]))
ORDER BY r.started_at, r.id
"""
        ),
        {"id": run_id, "scope": list(scope)},
    ).all()
    return [RunRow(*row) for row in rows]

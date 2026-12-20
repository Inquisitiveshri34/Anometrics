"""Deletes for the retention job. Every function returns the number of rows removed."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import CursorResult, text
from sqlalchemy.orm import Session


def _count(session: Session, sql: str, params: dict[str, object]) -> int:
    result = session.execute(text(sql), params)
    assert isinstance(result, CursorResult)
    return int(result.rowcount)


def delete_daily_metrics(session: Session, before: date) -> int:
    return _count(session, "DELETE FROM daily_metrics WHERE metric_date < :d", {"d": before})


def delete_alerts(session: Session, before: date) -> tuple[int, int]:
    """Old alerts (events and notifications cascade) and the anomalies that belonged to them.

    Returns (alerts, anomalies). Anomalies are removed first: their `alert_id` would otherwise be
    set to NULL and leave them behind.
    """
    anomalies = _count(
        session,
        "DELETE FROM anomalies WHERE alert_id IN (SELECT id FROM alerts WHERE metric_date < :d)",
        {"d": before},
    )
    alerts = _count(session, "DELETE FROM alerts WHERE metric_date < :d", {"d": before})
    return alerts, anomalies


def delete_job_runs(session: Session, before: datetime, keep: uuid.UUID) -> int:
    """Old runs (their children cascade); `keep` is the running retention run itself."""
    return _count(
        session,
        "DELETE FROM job_runs WHERE started_at < :t AND id <> :keep",
        {"t": before, "keep": keep},
    )


def delete_login_attempts(session: Session, before: datetime) -> int:
    return _count(session, "DELETE FROM login_attempts WHERE attempted_at < :t", {"t": before})


def delete_refresh_tokens(session: Session, before: datetime) -> int:
    return _count(session, "DELETE FROM refresh_tokens WHERE expires_at < :t", {"t": before})

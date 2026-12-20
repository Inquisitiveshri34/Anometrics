"""Retention job: delete data older than its window (NFR-12)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from anometrics.core.clock import Clock, SystemClock
from anometrics.core.errors import AnometricsError
from anometrics.core.logging import get_logger
from anometrics.repositories import jobs as jobs_repo
from anometrics.repositories import retention as repo

_log = get_logger(__name__)

METRICS_DAYS = 400
ALERTS_DAYS = 730
JOB_RUNS_DAYS = 90
LOGIN_ATTEMPTS_DAYS = 30
REFRESH_TOKENS_DAYS = 30


@dataclass(frozen=True, slots=True)
class RetentionResult:
    run_id: uuid.UUID | None  # None for a dry run: nothing is recorded
    status: str  # succeeded, or dry_run
    deleted: dict[str, int]


def _delete_all(session: Session, as_of: date, keep: uuid.UUID | None) -> dict[str, int]:
    instant = datetime.combine(as_of, time.min, tzinfo=UTC)
    alerts, anomalies = repo.delete_alerts(session, as_of - timedelta(days=ALERTS_DAYS))
    return {
        "daily_metrics": repo.delete_daily_metrics(session, as_of - timedelta(days=METRICS_DAYS)),
        "alerts": alerts,
        "anomalies": anomalies,
        "job_runs": repo.delete_job_runs(session, instant - timedelta(days=JOB_RUNS_DAYS), keep),
        "login_attempts": repo.delete_login_attempts(
            session, instant - timedelta(days=LOGIN_ATTEMPTS_DAYS)
        ),
        "refresh_tokens": repo.delete_refresh_tokens(
            session, instant - timedelta(days=REFRESH_TOKENS_DAYS)
        ),
    }


def run_retention(
    as_of: date,
    engine: Engine,
    *,
    clock: Clock | None = None,
    trigger: str = "manual",
    parent_run_id: uuid.UUID | None = None,
    dry_run: bool = False,
) -> RetentionResult:
    """Delete rows older than their window, counted back from `as_of` (00:00 UTC for timestamps).

    All deletes run in one transaction, so a failure leaves the data as it was. The run is
    recorded as a `retention` row in `job_runs` with the counts in `details`.

    With `dry_run` the same deletes run and are rolled back; the counts say what would go, and
    no run record is written.
    """
    clock = clock or SystemClock()
    sessions = sessionmaker(bind=engine, expire_on_commit=False)
    if dry_run:
        with sessions() as session:
            deleted = _delete_all(session, as_of, None)
            session.rollback()
        return RetentionResult(None, "dry_run", deleted)
    with sessions.begin() as session:
        run_id = jobs_repo.create_run(
            session,
            job_type="retention",
            trigger=trigger,
            started_at=clock.now(),
            parent_run_id=parent_run_id,
        )
    try:
        with sessions.begin() as session:
            deleted = _delete_all(session, as_of, run_id)
    except Exception as exc:
        message = exc.message if isinstance(exc, AnometricsError) else str(exc)
        _log.error("retention failed", error=message)
        with sessions.begin() as session:
            jobs_repo.finish_run(
                session,
                run_id,
                status="failed",
                finished_at=clock.now(),
                error_code="RETENTION_FAILED",
                error_message=message[:2000],
            )
        raise
    with sessions.begin() as session:
        jobs_repo.finish_run(
            session,
            run_id,
            status="succeeded",
            finished_at=clock.now(),
            details={"as_of": as_of.isoformat(), "deleted": deleted},
        )
    _log.info(
        "retention finished", retention_run_id=str(run_id), as_of=as_of.isoformat(), **deleted
    )
    return RetentionResult(run_id, "succeeded", deleted)

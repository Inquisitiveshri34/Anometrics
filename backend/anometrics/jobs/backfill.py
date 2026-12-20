"""Backfill: re-ingest a date range and re-score it day by day, optionally as a dry run.

Detection runs once per date in order, with `run_date = d + 1`, so baselines and the "flagged
days" exclusion build up exactly as they would have day by day (data-flow §4.1). Ingest and
detect are the scheduled jobs themselves, with their locks.

A dry run executes everything inside one transaction that is rolled back at the end: nothing is
saved, nothing is notified, and the result only counts what *would* have changed.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from anometrics.core.clock import Clock, SystemClock
from anometrics.core.errors import AnometricsError
from anometrics.core.logging import bind_run, get_logger
from anometrics.core.timeutil import date_range
from anometrics.jobs.detect import DetectJob
from anometrics.jobs.ingest import IngestJob
from anometrics.jobs.locks import is_held
from anometrics.jobs.notify import NotifyJob
from anometrics.repositories import accounts as accounts_repo
from anometrics.repositories import anomalies as anomalies_repo
from anometrics.repositories import jobs as jobs_repo
from anometrics.repositories.accounts import AccountRecord
from anometrics.sources.base import SourceAdapter

MAX_RANGE_DAYS = 400  # NFR-12: no more history is kept than this
_log = get_logger(__name__)


@dataclass(frozen=True, slots=True)
class BackfillResult:
    run_id: uuid.UUID | None
    status: str
    dry_run: bool
    account: str
    start: date
    end: date
    days: int
    ingest_skipped: bool
    rows_changed: int
    anomalies_created: int
    anomalies_retracted: int
    alerts_created: int
    notifications_sent: int


def validate_range(start: date, end: date) -> None:
    if end < start:
        raise AnometricsError("--to must not be before --from", "INVALID_RANGE")
    days = (end - start).days + 1
    if days > MAX_RANGE_DAYS:
        raise AnometricsError(
            f"a backfill covers at most {MAX_RANGE_DAYS} days; this range has {days}",
            "RANGE_TOO_LONG",
        )


def find_account(engine: Engine, external_id: str) -> AccountRecord:
    with Session(engine) as session:
        matches = [
            a for a in accounts_repo.get_active_accounts(session) if a.external_id == external_id
        ]
    if not matches:
        raise AnometricsError(f"account {external_id!r} not found", "ACCOUNT_NOT_FOUND")
    if len(matches) > 1:
        raise AnometricsError(
            f"account {external_id!r} exists in several sources", "ACCOUNT_AMBIGUOUS"
        )
    return matches[0]


def is_busy(engine: Engine, account_id: uuid.UUID) -> bool:
    """Whether an ingest or a detect run holds its lock for the account right now."""
    return is_held(engine, "ingest", account_id) or is_held(engine, "detect", account_id)


def start_run(
    engine: Engine,
    account: AccountRecord,
    start: date,
    end: date,
    *,
    trigger: str,
    clock: Clock | None = None,
) -> uuid.UUID:
    """Create the parent `backfill` run record, so a caller can hand its id out straight away."""
    with Session(engine) as session, session.begin():
        return jobs_repo.create_run(
            session,
            job_type="backfill",
            trigger=trigger,
            started_at=(clock or SystemClock()).now(),
            source=account.source,
            account_id=account.id,
            range_start=start,
            range_end=end,
        )


def backfill(
    account_external_id: str,
    start: date,
    end: date,
    *,
    dry_run: bool = False,
    notify: bool = False,
    engine: Engine | None = None,
    trigger: str = "manual",
    clock: Clock | None = None,
    source: SourceAdapter | None = None,
    run_id: uuid.UUID | None = None,
) -> BackfillResult:
    """Ingest `start..end` (live sources only), then re-score every date in order.

    `run_id` is a parent run created earlier by `start_run`. A real run creates its own record
    when none is given; a dry run only keeps one when a caller supplies it (the record lives
    outside the rolled-back transaction and carries the summary in `details`).
    """
    validate_range(start, end)
    if engine is None:
        from anometrics.db.session import get_engine

        engine = get_engine()
    clock = clock or SystemClock()
    account = find_account(engine, account_external_id)
    if not dry_run and run_id is None:
        run_id = start_run(engine, account, start, end, trigger=trigger, clock=clock)
    if run_id is not None:
        bind_run(run_id)
    _log.info(
        "backfill started",
        account=account.external_id,
        start=str(start),
        end=str(end),
        dry_run=dry_run,
        notify=notify,
    )

    try:
        result = _execute(
            engine, account, start, end, dry_run, notify, trigger, clock, source, run_id
        )
    except Exception as exc:
        if run_id is not None:
            code = exc.code if isinstance(exc, AnometricsError) else "BACKFILL_FAILED"
            message = exc.message if isinstance(exc, AnometricsError) else str(exc)
            _log.error("backfill failed", error_code=code, error=message)
            _finish(engine, run_id, "failed", clock, error_code=code, error_message=message[:2000])
        raise
    if run_id is not None:
        _finish(
            engine,
            run_id,
            result.status,
            clock,
            rows_upserted=result.rows_changed,
            anomalies_created=result.anomalies_created,
            anomalies_retracted=result.anomalies_retracted,
            alerts_created=result.alerts_created,
            notifications_sent=result.notifications_sent,
            details={
                "dry_run": dry_run,
                "notify": notify,
                "days": result.days,
                "ingest_skipped": result.ingest_skipped,
            },
        )
    _log.info("backfill finished", status=result.status, dry_run=dry_run)
    return result


def _execute(
    engine: Engine,
    account: AccountRecord,
    start: date,
    end: date,
    dry_run: bool,
    notify: bool,
    trigger: str,
    clock: Clock,
    source: SourceAdapter | None,
    run_id: uuid.UUID | None,
) -> BackfillResult:
    if not dry_run:
        return _work(engine, None, account, start, end, False, notify, trigger, clock, source, run_id)
    # Every job session joins this one connection, so a single rollback undoes the whole run.
    with engine.connect() as connection:
        outer = connection.begin()
        try:
            sessions = sessionmaker(
                bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False
            )
            return _work(
                engine, sessions, account, start, end, True, notify, trigger, clock, source, run_id
            )
        finally:
            outer.rollback()


def _work(
    engine: Engine,
    sessions: sessionmaker[Session] | None,
    account: AccountRecord,
    start: date,
    end: date,
    dry_run: bool,
    notify: bool,
    trigger: str,
    clock: Clock,
    source: SourceAdapter | None,
    run_id: uuid.UUID | None,
) -> BackfillResult:
    status = "succeeded"
    rows_changed = 0
    ingest_skipped = account.source != "google_ads"

    # 1. ingest. Dataset accounts have no live source to read again: their stored rows are
    #    re-scored as they are. Google Ads accounts are fetched for the range.
    if not ingest_skipped:
        if source is None:
            from anometrics.services.google_ads import build_source

            source = build_source(engine)
        ingest = IngestJob(source, engine, clock=clock, trigger=trigger, sessions=sessions).run(
            date_from=start,
            date_to=end,
            account_external_id=account.external_id,
            parent_run_id=run_id,
        )
        if ingest.status == "failed" or any(s.status == "skipped_locked" for s in ingest.summaries):
            raise _failure(ingest.status, [(s.status, s.error_code) for s in ingest.summaries])
        if ingest.status != "succeeded":
            status = "partial"
        rows_changed = sum(s.rows_upserted + s.rows_filled for s in ingest.summaries)

    # 2. every campaign is "dirty" on every day of the range
    days = date_range(start, end)
    factory = sessions or sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as session:
        campaigns = anomalies_repo.get_campaigns(session, account.id)
    dirty = {campaign.id: set(days) for campaign in campaigns}

    # 3. score the days in order, each as the run of the following morning
    created = retracted = alerts = 0
    alert_ids: list[uuid.UUID] = []
    detect = DetectJob(engine, clock=clock, trigger=trigger, sessions=sessions)
    for day in days:
        result = detect.run(
            as_of=day + timedelta(days=1),
            account_external_id=account.external_id,
            source=account.source,
            dirty=dirty,
            parent_run_id=run_id,
        )
        if result.status == "failed" or any(s.status == "skipped_locked" for s in result.summaries):
            raise _failure(result.status, [(s.status, s.error_code) for s in result.summaries])
        if result.status != "succeeded":
            status = "partial"
        created += result.anomalies_created
        retracted += result.anomalies_retracted
        alerts += result.alerts_created
        alert_ids.extend(result.alert_ids)

    # 4. notifications only on request, and never in a dry run (mail cannot be rolled back)
    sent = 0
    if notify and not dry_run and alert_ids:
        notified = NotifyJob(engine, clock=clock, trigger=trigger).run(
            alert_ids, parent_run_id=run_id
        )
        sent = notified.notifications_sent
        if notified.status != "succeeded":
            status = "partial"

    return BackfillResult(
        run_id=run_id,
        status=status,
        dry_run=dry_run,
        account=account.external_id,
        start=start,
        end=end,
        days=len(days),
        ingest_skipped=ingest_skipped,
        rows_changed=rows_changed,
        anomalies_created=created,
        anomalies_retracted=retracted,
        alerts_created=alerts,
        notifications_sent=sent,
    )


def _failure(status: str, accounts: list[tuple[str, str | None]]) -> AnometricsError:
    if any(s == "skipped_locked" for s, _ in accounts):
        return AnometricsError(
            "Another run is in progress for this account", "JOB_ALREADY_RUNNING"
        )
    code = next((c for _, c in accounts if c), "BACKFILL_FAILED")
    return AnometricsError(f"the backfill stopped: {status} ({code})", code)


def _finish(
    engine: Engine, run_id: uuid.UUID, status: str, clock: Clock, **fields: object
) -> None:
    with Session(engine) as session, session.begin():
        jobs_repo.finish_run(
            session,
            run_id,
            status=status,
            finished_at=clock.now(),
            **fields,  # type: ignore[arg-type]
        )

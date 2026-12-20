"""Ingest job: source adapter -> database, one transaction per account."""

from __future__ import annotations

import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any, Protocol, runtime_checkable

from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from anometrics.core.clock import Clock, SystemClock
from anometrics.core.errors import AnometricsError, LockNotAcquired
from anometrics.core.logging import bind_account, bind_run, get_logger, unbind_account
from anometrics.core.timeutil import local_today, validate_tz
from anometrics.jobs.context import RunContext
from anometrics.jobs.locks import advisory_lock
from anometrics.repositories import accounts as accounts_repo
from anometrics.repositories import campaigns as campaigns_repo
from anometrics.repositories import jobs as jobs_repo
from anometrics.repositories import metrics as metrics_repo
from anometrics.sources.base import AccountInfo, SourceAdapter
from anometrics.sources.google_ads_errors import RunStopped

DEFAULT_HISTORY_DAYS = 90
# Error codes that leave an account `partial` (it may succeed on a later run) instead of `failed`.
PARTIAL_CODES = frozenset({"QUOTA_EXHAUSTED"})
_log = get_logger(__name__)


@dataclass(frozen=True, slots=True)
class AccountSummary:
    account: str
    status: str
    range_start: date | None = None
    range_end: date | None = None
    rows_read: int = 0
    rows_upserted: int = 0
    rows_filled: int = 0
    error_code: str | None = None


@dataclass(frozen=True, slots=True)
class IngestResult:
    run_id: uuid.UUID
    status: str
    dirty: dict[uuid.UUID, set[date]]
    summaries: list[AccountSummary] = field(default_factory=list)


@dataclass(slots=True)
class _Outcome:
    range_start: date
    range_end: date
    rows_read: int
    rows_upserted: int
    rows_filled: int
    dirty: dict[uuid.UUID, set[date]]


@runtime_checkable
class _RefreshableSource(Protocol):
    """Sources whose account metadata can change at the source (Google Ads)."""

    def refresh_account(self, account: AccountInfo) -> AccountInfo: ...


class IngestJob:
    def __init__(
        self,
        source: SourceAdapter,
        engine: Engine,
        *,
        clock: Clock | None = None,
        trigger: str = "manual",
        dataset_id: str | None = None,
        sessions: sessionmaker[Session] | None = None,
    ) -> None:
        self._source = source
        self._engine = engine
        # `sessions` lets a caller (dry-run backfill) route every write into one transaction.
        self._sessions = sessions or sessionmaker(bind=engine, expire_on_commit=False)
        self._clock: Clock = clock or SystemClock()
        self._trigger = trigger
        self._dataset_id = dataset_id

    # -- public ----------------------------------------------------------------------------------

    def run(
        self,
        *,
        as_of: date | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        account_external_id: str | None = None,
        parent_run_id: uuid.UUID | None = None,
    ) -> IngestResult:
        infos = self._source.list_accounts()
        if account_external_id is not None:
            infos = [a for a in infos if a.external_id == account_external_id]
            if not infos:
                raise AnometricsError(
                    f"account {account_external_id!r} not found in source", "ACCOUNT_NOT_FOUND"
                )

        with self._sessions.begin() as session:
            parent_id = jobs_repo.create_run(
                session,
                job_type="ingest",
                trigger=self._trigger,
                started_at=self._clock.now(),
                source=self._source.name,
                parent_run_id=parent_run_id,
            )
        bind_run(parent_id)
        _log.info("ingest started", accounts=len(infos))

        summaries: list[AccountSummary] = []
        dirty: dict[uuid.UUID, set[date]] = defaultdict(set)
        stopped: RunStopped | None = None
        try:
            for info in infos:
                try:
                    summary, account_dirty = self._ingest_account(
                        info, parent_id, as_of, date_from, date_to
                    )
                except RunStopped as exc:  # no account can work: do not try the others
                    summaries.append(
                        AccountSummary(info.external_id, "failed", error_code=exc.code)
                    )
                    stopped = exc
                    break
                summaries.append(summary)
                for campaign_id, days in account_dirty.items():
                    dirty[campaign_id] |= days
        finally:
            unbind_account()

        statuses = {s.status for s in summaries}
        status = "failed" if stopped is not None else _parent_status(statuses)
        with self._sessions.begin() as session:
            jobs_repo.finish_run(
                session,
                parent_id,
                status=status,
                finished_at=self._clock.now(),
                rows_read=sum(s.rows_read for s in summaries),
                rows_upserted=sum(s.rows_upserted for s in summaries),
                rows_filled=sum(s.rows_filled for s in summaries),
                error_code=stopped.code if stopped is not None else None,
                error_message=stopped.message[:2000] if stopped is not None else None,
            )
        _log.info("ingest finished", status=status)
        return IngestResult(parent_id, status, dict(dirty), summaries)

    # -- per account -----------------------------------------------------------------------------

    def _ingest_account(
        self,
        info: AccountInfo,
        parent_id: uuid.UUID,
        as_of: date | None,
        date_from: date | None,
        date_to: date | None,
    ) -> tuple[AccountSummary, dict[uuid.UUID, set[date]]]:
        # The account row is needed first: the lock key and the run record use its id.
        with self._sessions.begin() as session:
            account_id = accounts_repo.upsert_account(
                session, self._source.name, info, self._dataset_id
            )
            child_id = jobs_repo.create_run(
                session,
                job_type="ingest",
                trigger=self._trigger,
                started_at=self._clock.now(),
                source=self._source.name,
                parent_run_id=parent_id,
                account_id=account_id,
            )
        bind_account(account_id)
        ctx = RunContext(child_id, self._clock, _log.bind(child_run_id=str(child_id)))

        try:
            with (
                self._engine.connect() as lock_conn,
                advisory_lock(lock_conn, "ingest", account_id),
                self._sessions() as session,
            ):
                try:
                    outcome = self._work(session, ctx, info, account_id, as_of, date_from, date_to)
                    session.commit()
                except BaseException:
                    session.rollback()
                    raise
        except LockNotAcquired:
            ctx.logger.warning("account locked, skipped")
            self._finish(child_id, "skipped_locked")
            return AccountSummary(info.external_id, "skipped_locked"), {}
        except Exception as exc:
            code = exc.code if isinstance(exc, AnometricsError) else "INGEST_FAILED"
            message = exc.message if isinstance(exc, AnometricsError) else str(exc)
            ctx.logger.error("account ingest failed", error_code=code, error=message)
            status = "partial" if code in PARTIAL_CODES else "failed"
            self._finish(child_id, status, error_code=code, error_message=message[:2000])
            if isinstance(exc, RunStopped):
                raise
            return AccountSummary(info.external_id, status, error_code=code), {}

        self._finish(
            child_id,
            "succeeded",
            rows_read=outcome.rows_read,
            rows_upserted=outcome.rows_upserted,
            rows_filled=outcome.rows_filled,
            range_start=outcome.range_start,
            range_end=outcome.range_end,
        )
        ctx.logger.info(
            "account ingested",
            rows_read=outcome.rows_read,
            rows_upserted=outcome.rows_upserted,
            rows_filled=outcome.rows_filled,
        )
        return (
            AccountSummary(
                info.external_id,
                "succeeded",
                outcome.range_start,
                outcome.range_end,
                outcome.rows_read,
                outcome.rows_upserted,
                outcome.rows_filled,
            ),
            outcome.dirty,
        )

    def _work(
        self,
        session: Session,
        ctx: RunContext,
        info: AccountInfo,
        account_id: uuid.UUID,
        as_of: date | None,
        date_from: date | None,
        date_to: date | None,
    ) -> _Outcome:
        if isinstance(self._source, _RefreshableSource):
            info = self._source.refresh_account(
                info
            )  # name, currency or time zone may have changed
        validate_tz(info.time_zone)
        today = as_of or local_today(info.time_zone, ctx.clock.now())

        # 2. metadata
        accounts_repo.upsert_account(session, self._source.name, info, self._dataset_id)

        # planning (needs the existing history and the account's settings)
        if date_from is not None and date_to is not None:
            start, end = date_from, date_to
        elif not metrics_repo.has_metrics(session, account_id):
            earliest = self._source.earliest_date(info)
            start = (
                earliest if earliest is not None else today - timedelta(days=DEFAULT_HISTORY_DAYS)
            )
            end = today - timedelta(days=1)
        else:
            start = today - timedelta(days=accounts_repo.get_lookback_days(session, account_id))
            end = today - timedelta(days=1)

        # 3. campaigns
        campaign_infos = self._source.list_campaigns(info)
        campaigns_repo.upsert_campaigns(
            session, account_id, campaign_infos, today - timedelta(days=1)
        )
        ids = campaigns_repo.get_campaign_ids(session, account_id)

        # 4. fetch + upsert
        values: list[metrics_repo.MetricValues] = []
        for row in self._source.fetch_daily_metrics(info, start, end):
            campaign_id = ids.get(row.campaign_external_id)
            if campaign_id is None:
                raise AnometricsError(
                    f"metrics for unknown campaign {row.campaign_external_id!r}", "UNKNOWN_CAMPAIGN"
                )
            values.append(
                metrics_repo.MetricValues(
                    campaign_id,
                    row.metric_date,
                    row.impressions,
                    row.clicks,
                    row.cost_micros,
                    row.conversions,
                    row.conversion_value_micros,
                )
            )
        dirty_pairs = metrics_repo.upsert_daily_metrics(session, values, ctx.run_id)

        # 5. first activity
        campaigns_repo.update_first_active_dates(session, account_id)

        # 6. the fetch succeeded -> unknown days of enabled campaigns are true zeros
        filled = metrics_repo.gap_fill(session, account_id, start, end, ctx.run_id)

        dirty: dict[uuid.UUID, set[date]] = defaultdict(set)
        for campaign_id, day in dirty_pairs:
            dirty[campaign_id].add(day)
        return _Outcome(start, end, len(values), len(dirty_pairs), filled, dict(dirty))

    def _finish(self, run_id: uuid.UUID, status: str, **fields: Any) -> None:
        range_start = fields.pop("range_start", None)
        range_end = fields.pop("range_end", None)
        with self._sessions.begin() as session:
            if range_start is not None and range_end is not None:
                jobs_repo.set_range(session, run_id, range_start, range_end)
            jobs_repo.finish_run(
                session, run_id, status=status, finished_at=self._clock.now(), **fields
            )


def _parent_status(statuses: set[str]) -> str:
    if statuses == {"succeeded"}:
        return "succeeded"
    if statuses == {"failed"}:
        return "failed"
    if not statuses:
        return "succeeded"
    return "partial"

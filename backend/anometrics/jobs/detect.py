"""Detect job: score every campaign, store anomalies, group them into one alert per day."""

from __future__ import annotations

import uuid
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from anometrics.core.clock import Clock, SystemClock
from anometrics.core.errors import AnometricsError, LockNotAcquired
from anometrics.core.logging import bind_account, bind_run, get_logger, unbind_account
from anometrics.core.timeutil import local_today, simulated_run_time
from anometrics.detect import CampaignActivity, DetectionSettings, score_campaign, targets_for
from anometrics.jobs.context import RunContext
from anometrics.jobs.locks import advisory_lock
from anometrics.repositories import accounts as accounts_repo
from anometrics.repositories import alerts as alerts_repo
from anometrics.repositories import anomalies as anomalies_repo
from anometrics.repositories import jobs as jobs_repo
from anometrics.repositories import settings as settings_repo
from anometrics.repositories.accounts import AccountRecord
from anometrics.repositories.anomalies import CampaignRecord

_log = get_logger(__name__)


@dataclass(frozen=True, slots=True)
class DetectSummary:
    account: str
    status: str
    anomalies_created: int = 0
    anomalies_retracted: int = 0
    alerts_created: int = 0
    campaigns_failed: int = 0
    error_code: str | None = None


@dataclass(frozen=True, slots=True)
class DetectResult:
    status: str
    alert_ids: list[uuid.UUID]  # alerts that need a notification
    summaries: list[DetectSummary] = field(default_factory=list)

    @property
    def anomalies_created(self) -> int:
        return sum(s.anomalies_created for s in self.summaries)

    @property
    def anomalies_retracted(self) -> int:
        return sum(s.anomalies_retracted for s in self.summaries)

    @property
    def alerts_created(self) -> int:
        return sum(s.alerts_created for s in self.summaries)


@dataclass(slots=True)
class _Counts:
    anomalies_created: int = 0
    anomalies_retracted: int = 0
    alerts_created: int = 0
    campaigns_failed: int = 0
    notify: list[uuid.UUID] = field(default_factory=list)


class DetectJob:
    def __init__(
        self,
        engine: Engine,
        *,
        clock: Clock | None = None,
        trigger: str = "manual",
        sessions: sessionmaker[Session] | None = None,
    ) -> None:
        self._engine = engine
        # `sessions` lets a caller (dry-run backfill) route every write into one transaction.
        self._sessions = sessions or sessionmaker(bind=engine, expire_on_commit=False)
        self._clock: Clock = clock or SystemClock()
        self._trigger = trigger

    def run(
        self,
        *,
        as_of: date | None = None,
        account_external_id: str | None = None,
        account_external_ids: Collection[str] | None = None,
        source: str | None = None,
        dirty: Mapping[uuid.UUID, Collection[date]] | None = None,
        parent_run_id: uuid.UUID | None = None,
    ) -> DetectResult:
        """Detect for every active account (or the ones named); one run record per account.

        `dirty` maps campaign ids to the dates ingest just created or revised.
        """
        with self._sessions() as session:
            accounts = accounts_repo.get_active_accounts(session, source)
        if account_external_id is not None:
            accounts = [a for a in accounts if a.external_id == account_external_id]
            if not accounts:
                raise AnometricsError(
                    f"account {account_external_id!r} not found", "ACCOUNT_NOT_FOUND"
                )
        if account_external_ids is not None:
            accounts = [a for a in accounts if a.external_id in account_external_ids]

        summaries: list[DetectSummary] = []
        notify: list[uuid.UUID] = []
        try:
            for account in accounts:
                summary, alert_ids = self._detect_account(
                    account, as_of, dirty or {}, parent_run_id
                )
                summaries.append(summary)
                notify.extend(alert_ids)
        finally:
            unbind_account()
        status = _overall_status({s.status for s in summaries})
        return DetectResult(status, notify, summaries)

    # -- per account -----------------------------------------------------------------------------

    def _detect_account(
        self,
        account: AccountRecord,
        as_of: date | None,
        dirty: Mapping[uuid.UUID, Collection[date]],
        parent_run_id: uuid.UUID | None,
    ) -> tuple[DetectSummary, list[uuid.UUID]]:
        with self._sessions.begin() as session:
            run_id = jobs_repo.create_run(
                session,
                job_type="detect",
                trigger=self._trigger,
                started_at=self._clock.now(),
                source=account.source,
                parent_run_id=parent_run_id,
                account_id=account.id,
            )
        bind_run(run_id)
        bind_account(account.id)
        ctx = RunContext(run_id, self._clock, _log.bind(account=account.external_id))

        try:
            with (
                self._engine.connect() as lock_conn,
                advisory_lock(lock_conn, "detect", account.id),
                self._sessions() as session,
            ):
                try:
                    counts = self._work(session, ctx, account, as_of, dirty)
                    session.commit()
                except BaseException:
                    session.rollback()
                    raise
        except LockNotAcquired:
            ctx.logger.warning("account locked, skipped")
            self._finish(run_id, "skipped_locked")
            return DetectSummary(account.external_id, "skipped_locked"), []
        except Exception as exc:
            code = exc.code if isinstance(exc, AnometricsError) else "DETECT_FAILED"
            message = exc.message if isinstance(exc, AnometricsError) else str(exc)
            ctx.logger.error("account detect failed", error_code=code, error=message)
            self._finish(run_id, "failed", error_code=code, error_message=message[:2000])
            return DetectSummary(account.external_id, "failed", error_code=code), []

        status = "partial" if counts.campaigns_failed else "succeeded"
        self._finish(
            run_id,
            status,
            anomalies_created=counts.anomalies_created,
            anomalies_retracted=counts.anomalies_retracted,
            alerts_created=counts.alerts_created,
            details={"campaigns_failed": counts.campaigns_failed},
        )
        ctx.logger.info(
            "account scored",
            anomalies_created=counts.anomalies_created,
            anomalies_retracted=counts.anomalies_retracted,
            alerts_created=counts.alerts_created,
        )
        summary = DetectSummary(
            account.external_id,
            status,
            counts.anomalies_created,
            counts.anomalies_retracted,
            counts.alerts_created,
            counts.campaigns_failed,
        )
        return summary, counts.notify

    def _work(
        self,
        session: Session,
        ctx: RunContext,
        account: AccountRecord,
        as_of: date | None,
        dirty: Mapping[uuid.UUID, Collection[date]],
    ) -> _Counts:
        settings = settings_repo.get_detection_settings(session, account.id)
        now = ctx.clock.now()
        run_date = as_of or local_today(account.time_zone, now)  # §4.1
        # A replay (`--as-of`) records what it finds at the simulated run time, not the wall clock.
        stamp = simulated_run_time(as_of, account.time_zone) if as_of else None
        counts = _Counts()
        for campaign in anomalies_repo.get_campaigns(session, account.id):
            part = _Counts()
            try:
                # A savepoint per campaign: one failing campaign cannot spoil the others.
                with session.begin_nested():
                    self._detect_campaign(
                        session,
                        ctx,
                        campaign,
                        settings,
                        run_date,
                        dirty.get(campaign.id, ()),
                        part,
                        stamp,
                    )
            except Exception as exc:
                ctx.logger.error(
                    "campaign detect failed", campaign=str(campaign.id), error=str(exc)
                )
                counts.campaigns_failed += 1
                continue
            counts.anomalies_created += part.anomalies_created
            counts.anomalies_retracted += part.anomalies_retracted
            counts.alerts_created += part.alerts_created
            counts.notify.extend(part.notify)
        return counts

    def _detect_campaign(
        self,
        session: Session,
        ctx: RunContext,
        campaign: CampaignRecord,
        settings: DetectionSettings,
        run_date: date,
        dirty_dates: Collection[date],
        counts: _Counts,
        stamp: datetime | None = None,
    ) -> None:
        window = settings.window_days
        targets = targets_for(run_date, settings, dirty_dates)
        earliest = min(day for _, day in targets.metric_targets)
        # Brief §4.2 asks for [run_date - 2W - 7, run_date - 1]; reaching back 2W before the
        # oldest target keeps revised (dirty) days and long conversion lags fully covered.
        start = min(
            run_date - timedelta(days=2 * window + 7), earliest - timedelta(days=2 * window)
        )
        end = run_date - timedelta(days=1)

        series = anomalies_repo.load_series(session, campaign.id, start, end)
        flagged = anomalies_repo.load_active_flagged(session, campaign.id, start, end)
        activity = CampaignActivity(
            campaign.first_active_date,
            campaign.status_changed_on if campaign.status != "ENABLED" else None,
        )
        result = score_campaign(
            series, targets=targets, flagged=flagged, settings=settings, activity=activity
        )

        affected: set[date] = set()
        changed: set[uuid.UUID] = set()
        for anomaly in result.anomalies:
            stored = anomalies_repo.upsert_anomaly(session, campaign.id, anomaly, ctx.run_id, stamp)
            affected.add(anomaly.day)
            if stored.created or stored.reactivated:
                changed.add(stored.id)
                counts.anomalies_created += 1
        for metric, day in result.retractions:
            if anomalies_repo.retract(session, campaign.id, metric, day, ctx.run_id, stamp):
                counts.anomalies_retracted += 1
                affected.add(day)

        muted = alerts_repo.is_campaign_muted(session, campaign.id, ctx.clock.now())
        for day in sorted(affected):
            sync = alerts_repo.sync_alert(
                session, campaign, day, changed_anomaly_ids=changed, muted_now=muted, at=stamp
            )
            if sync.created:
                counts.alerts_created += 1
            if sync.needs_notification and sync.alert_id is not None:
                counts.notify.append(sync.alert_id)

    def _finish(self, run_id: uuid.UUID, status: str, **fields: Any) -> None:
        with self._sessions.begin() as session:
            jobs_repo.finish_run(
                session, run_id, status=status, finished_at=self._clock.now(), **fields
            )


def _overall_status(statuses: set[str]) -> str:
    if not statuses or statuses == {"succeeded"}:
        return "succeeded"
    if statuses == {"failed"}:
        return "failed"
    return "partial"

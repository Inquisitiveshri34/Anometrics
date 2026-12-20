"""Pipeline job: ingest -> detect -> notify under one parent run record."""

from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import Engine
from sqlalchemy.orm import sessionmaker

from anometrics.core.clock import Clock, SystemClock
from anometrics.core.errors import AnometricsError
from anometrics.core.logging import bind_run, get_logger
from anometrics.jobs.detect import DetectJob, DetectResult
from anometrics.jobs.ingest import IngestJob, IngestResult
from anometrics.jobs.notify import NotifyJob, NotifyResult
from anometrics.jobs.retention import run_retention
from anometrics.repositories import jobs as jobs_repo
from anometrics.sources.base import SourceAdapter

_log = get_logger(__name__)
SUNDAY = 6


def _elapsed_ms(began: float) -> int:
    return round((time.monotonic() - began) * 1000)


@dataclass(frozen=True, slots=True)
class PipelineResult:
    run_id: uuid.UUID
    status: str
    ingest: IngestResult | None = None
    detect: DetectResult | None = None
    notify: NotifyResult | None = None
    alerts_to_notify: list[uuid.UUID] = field(default_factory=list)

    @property
    def anomalies_created(self) -> int:
        return self.detect.anomalies_created if self.detect else 0

    @property
    def alerts_created(self) -> int:
        return self.detect.alerts_created if self.detect else 0


class PipelineJob:
    def __init__(
        self,
        source: SourceAdapter,
        engine: Engine,
        *,
        clock: Clock | None = None,
        trigger: str = "manual",
        dataset_id: str | None = None,
    ) -> None:
        self._source = source
        self._engine = engine
        self._sessions = sessionmaker(bind=engine, expire_on_commit=False)
        self._clock: Clock = clock or SystemClock()
        self._trigger = trigger
        self._dataset_id = dataset_id

    def start(self) -> uuid.UUID:
        """Create the run record now, so a caller can hand its id out before the work begins."""
        with self._sessions.begin() as session:
            return jobs_repo.create_run(
                session,
                job_type="pipeline",
                trigger=self._trigger,
                started_at=self._clock.now(),
                source=self._source.name,
            )

    def run(self, *, as_of: date | None = None, run_id: uuid.UUID | None = None) -> PipelineResult:
        pipeline_id = run_id if run_id is not None else self.start()
        bind_run(pipeline_id)
        began = time.monotonic()
        _log.info("pipeline started", source=self._source.name)

        try:
            ingest = IngestJob(
                self._source,
                self._engine,
                clock=self._clock,
                trigger=self._trigger,
                dataset_id=self._dataset_id,
            ).run(as_of=as_of, parent_run_id=pipeline_id)

            # Only accounts whose data is fresh are scored.
            fresh = {s.account for s in ingest.summaries if s.status == "succeeded"}
            detect = DetectJob(self._engine, clock=self._clock, trigger=self._trigger).run(
                as_of=as_of,
                account_external_ids=fresh,
                source=self._source.name,
                dirty=ingest.dirty,
                parent_run_id=pipeline_id,
            )
            notify = NotifyJob(self._engine, clock=self._clock, trigger=self._trigger).run(
                detect.alert_ids, parent_run_id=pipeline_id
            )
        except Exception as exc:
            code = exc.code if isinstance(exc, AnometricsError) else "PIPELINE_FAILED"
            message = exc.message if isinstance(exc, AnometricsError) else str(exc)
            _log.error("pipeline failed", error_code=code, error=message)
            self._finish(pipeline_id, "failed", error_code=code, error_message=message[:2000])
            _log.error(
                "pipeline_finished",
                status="failed",
                duration_ms=_elapsed_ms(began),
                error_code=code,
            )
            raise

        retention_failed = False
        run_date = as_of if as_of is not None else self._clock.now().date()
        if run_date.weekday() == SUNDAY:
            # Weekly maintenance rides along with the Sunday run, as a child of this run.
            try:
                run_retention(
                    run_date,
                    self._engine,
                    clock=self._clock,
                    trigger=self._trigger,
                    parent_run_id=pipeline_id,
                )
            except Exception as exc:  # retention must never hide the day's alerts
                retention_failed = True
                _log.error("retention step failed", error=str(exc))

        status = _status(ingest.status, detect.status, notify.status)
        if retention_failed and status == "succeeded":
            status = "partial"
        self._finish(
            pipeline_id,
            status,
            anomalies_created=detect.anomalies_created,
            anomalies_retracted=detect.anomalies_retracted,
            alerts_created=detect.alerts_created,
            notifications_sent=notify.notifications_sent,
            notifications_failed=notify.notifications_failed,
            rows_read=sum(s.rows_read for s in ingest.summaries),
            rows_upserted=sum(s.rows_upserted for s in ingest.summaries),
            rows_filled=sum(s.rows_filled for s in ingest.summaries),
        )
        _log.log(
            logging.INFO if status == "succeeded" else logging.WARNING,
            "pipeline_finished",
            status=status,
            duration_ms=_elapsed_ms(began),
            anomalies_created=detect.anomalies_created,
            alerts_created=detect.alerts_created,
            notifications_sent=notify.notifications_sent,
            notifications_failed=notify.notifications_failed,
            rows_upserted=sum(s.rows_upserted for s in ingest.summaries),
        )
        return PipelineResult(pipeline_id, status, ingest, detect, notify, detect.alert_ids)

    def _finish(
        self,
        run_id: uuid.UUID,
        status: str,
        *,
        anomalies_created: int = 0,
        anomalies_retracted: int = 0,
        alerts_created: int = 0,
        notifications_sent: int = 0,
        notifications_failed: int = 0,
        rows_read: int = 0,
        rows_upserted: int = 0,
        rows_filled: int = 0,
        error_code: str | None = None,
        error_message: str | None = None,
    ) -> None:
        with self._sessions.begin() as session:
            jobs_repo.finish_run(
                session,
                run_id,
                status=status,
                finished_at=self._clock.now(),
                rows_read=rows_read,
                rows_upserted=rows_upserted,
                rows_filled=rows_filled,
                anomalies_created=anomalies_created,
                anomalies_retracted=anomalies_retracted,
                alerts_created=alerts_created,
                notifications_sent=notifications_sent,
                notifications_failed=notifications_failed,
                error_code=error_code,
                error_message=error_message,
            )


def _status(ingest: str, *later: str) -> str:
    """`succeeded` only when every step did; no fresh data at all means `failed`."""
    if ingest == "failed":
        return "failed"
    if ingest == "succeeded" and all(s == "succeeded" for s in later):
        return "succeeded"
    return "partial"


def record_failed_run(
    engine: Engine,
    *,
    job_type: str,
    source: str,
    trigger: str,
    error_code: str,
    error_message: str,
    clock: Clock | None = None,
) -> uuid.UUID:
    """Record a run that failed before it could start (the source could not even be built).

    Without this record the failure would leave no trace, and `/status` and the banner would
    keep saying the data is fine.
    """
    clock = clock or SystemClock()
    with sessionmaker(bind=engine).begin() as session:
        run_id = jobs_repo.create_run(
            session, job_type=job_type, trigger=trigger, started_at=clock.now(), source=source
        )
        jobs_repo.finish_run(
            session,
            run_id,
            status="failed",
            finished_at=clock.now(),
            error_code=error_code,
            error_message=error_message[:2000],
        )
    _log.error("run failed before it started", error_code=error_code, run_id=str(run_id))
    if job_type == "pipeline":
        # The event the monitoring alert watches, so a pipeline that never began is caught too.
        _log.error(
            "pipeline_finished",
            status="failed",
            run_id=str(run_id),
            duration_ms=0,
            error_code=error_code,
        )
    return run_id

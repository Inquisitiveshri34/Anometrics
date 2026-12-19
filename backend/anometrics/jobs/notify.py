"""Notify job: in-app notifications for the alerts a detect run produced."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import Engine
from sqlalchemy.orm import sessionmaker

from anometrics.core.clock import Clock, SystemClock
from anometrics.core.errors import AnometricsError
from anometrics.core.logging import bind_run, get_logger
from anometrics.repositories import jobs as jobs_repo
from anometrics.repositories import notifications as notifications_repo

_log = get_logger(__name__)


@dataclass(frozen=True, slots=True)
class NotifyResult:
    run_id: uuid.UUID
    status: str
    notifications_sent: int = 0


class NotifyJob:
    def __init__(
        self, engine: Engine, *, clock: Clock | None = None, trigger: str = "manual"
    ) -> None:
        self._sessions = sessionmaker(bind=engine, expire_on_commit=False)
        self._clock: Clock = clock or SystemClock()
        self._trigger = trigger

    def run(
        self, alert_ids: Sequence[uuid.UUID], *, parent_run_id: uuid.UUID | None = None
    ) -> NotifyResult:
        """Notify every user linked to each alert's account. Always records a run."""
        with self._sessions.begin() as session:
            run_id = jobs_repo.create_run(
                session,
                job_type="notify",
                trigger=self._trigger,
                started_at=self._clock.now(),
                parent_run_id=parent_run_id,
            )
        bind_run(run_id)
        try:
            with self._sessions.begin() as session:
                sent = notifications_repo.create_in_app(
                    session, list(dict.fromkeys(alert_ids)), self._clock.now()
                )
        except Exception as exc:
            code = exc.code if isinstance(exc, AnometricsError) else "NOTIFY_FAILED"
            _log.error("notify failed", error_code=code, error=str(exc))
            self._finish(run_id, "failed", error_code=code, error_message=str(exc)[:2000])
            return NotifyResult(run_id, "failed")
        self._finish(run_id, "succeeded", notifications_sent=sent)
        _log.info("notify finished", alerts=len(alert_ids), notifications_sent=sent)
        return NotifyResult(run_id, "succeeded", sent)

    def _finish(
        self,
        run_id: uuid.UUID,
        status: str,
        *,
        notifications_sent: int = 0,
        error_code: str | None = None,
        error_message: str | None = None,
    ) -> None:
        with self._sessions.begin() as session:
            jobs_repo.finish_run(
                session,
                run_id,
                status=status,
                finished_at=self._clock.now(),
                notifications_sent=notifications_sent,
                error_code=error_code,
                error_message=error_message,
            )

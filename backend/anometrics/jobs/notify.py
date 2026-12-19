"""Notify job: in-app notifications for the alerts a detect run produced."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from anometrics.alerts.mailer import Mailer, get_mailer, send_with_retry
from anometrics.alerts.templates.context import Links, RenderContext
from anometrics.alerts.templates.render import render_alert
from anometrics.core.clock import Clock, SystemClock
from anometrics.core.config import Settings, get_settings
from anometrics.core.errors import AnometricsError
from anometrics.core.logging import bind_run, get_logger
from anometrics.repositories import alerts as alerts_repo
from anometrics.repositories import jobs as jobs_repo
from anometrics.repositories import notifications as notifications_repo
from anometrics.repositories.notifications import EmailTarget

_log = get_logger(__name__)


@dataclass(frozen=True, slots=True)
class NotifyResult:
    run_id: uuid.UUID
    status: str
    notifications_sent: int = 0
    notifications_failed: int = 0


class NotifyJob:
    def __init__(
        self,
        engine: Engine,
        *,
        clock: Clock | None = None,
        trigger: str = "manual",
        mailer: Mailer | None = None,
        settings: Settings | None = None,
    ) -> None:
        self._sessions = sessionmaker(bind=engine, expire_on_commit=False)
        self._clock: Clock = clock or SystemClock()
        self._trigger = trigger
        self._settings = settings or get_settings()
        self._mailer = mailer

    def _get_mailer(self) -> Mailer:
        if self._mailer is None:
            self._mailer = get_mailer(self._settings)
        return self._mailer

    def run(
        self, alert_ids: Sequence[uuid.UUID], *, parent_run_id: uuid.UUID | None = None
    ) -> NotifyResult:
        """In-app for every user linked to each alert's account, email to the account's recipients.

        Always records a run. A failed email never stops the in-app notification or the other
        emails: it is recorded on its own row and counted in `notifications_failed`.
        """
        with self._sessions.begin() as session:
            run_id = jobs_repo.create_run(
                session,
                job_type="notify",
                trigger=self._trigger,
                started_at=self._clock.now(),
                parent_run_id=parent_run_id,
            )
        bind_run(run_id)
        unique_ids = list(dict.fromkeys(alert_ids))
        try:
            with self._sessions.begin() as session:
                sent = notifications_repo.create_in_app(session, unique_ids, self._clock.now())
            emailed, failed = self._send_emails(unique_ids)
        except Exception as exc:
            code = exc.code if isinstance(exc, AnometricsError) else "NOTIFY_FAILED"
            _log.error("notify failed", error_code=code, error=str(exc))
            self._finish(run_id, "failed", error_code=code, error_message=str(exc)[:2000])
            return NotifyResult(run_id, "failed")
        sent += emailed
        # A mail failure is recorded (notification row, run counter, log) and marks the run
        # `partial`; it is not `failed`, because the in-app notification went out regardless.
        status = "partial" if failed else "succeeded"
        self._finish(run_id, status, notifications_sent=sent, notifications_failed=failed)
        _log.info("notify finished", alerts=len(alert_ids), notifications_sent=sent, failed=failed)
        return NotifyResult(run_id, status, sent, failed)

    # -- email ---------------------------------------------------------------------------------

    def _send_emails(self, alert_ids: Sequence[uuid.UUID]) -> tuple[int, int]:
        """Email each alert to its recipients. Returns `(sent, failed)`."""
        with self._sessions() as session:
            targets = notifications_repo.load_email_targets(session, alert_ids, self._clock.now())
        sent = failed = 0
        for target in targets:
            try:
                ok, bad = self._email_alert(target)
            except Exception as exc:  # one broken alert must not stop the others
                _log.error("email for alert failed", alert=str(target.alert_id), error=str(exc))
                ok, bad = 0, 1
            sent += ok
            failed += bad
        return sent, failed

    def _email_alert(self, target: EmailTarget) -> tuple[int, int]:
        base = self._settings.app_base_url.rstrip("/")
        pending: list[tuple[uuid.UUID, str]] = []
        with self._sessions.begin() as session:
            # Claim every recipient first: the unique key makes a repeat run find nothing to do.
            for recipient in target.recipients:
                row = notifications_repo.claim_email(
                    session,
                    target.alert_id,
                    recipient,
                    target.severity,
                    status="skipped_muted" if target.is_muted else "pending",
                )
                if row is not None and not target.is_muted:
                    pending.append((row, recipient))
            if not pending:
                return 0, 0
            rendered = render_alert(self._context(session, target, base))
        mailer = self._get_mailer()
        sent = failed = 0
        for notification_id, recipient in pending:
            delivery = send_with_retry(
                mailer,
                recipient,
                rendered.email_subject,
                rendered.email_text,
                rendered.email_html,
                base_seconds=self._settings.mail_retry_base_seconds,
            )
            with self._sessions.begin() as session:
                notifications_repo.finish_email(
                    session,
                    notification_id,
                    sent=delivery.sent,
                    attempts=delivery.attempts,
                    error=delivery.error,
                    at=self._clock.now(),
                )
            if delivery.sent:
                sent += 1
            else:
                failed += 1
                _log.warning(
                    "email not delivered", alert=str(target.alert_id), error=delivery.error
                )
        return sent, failed

    @staticmethod
    def _context(session: Session, target: EmailTarget, base: str) -> RenderContext:
        active = alerts_repo.load_active_anomalies(session, target.campaign_id, target.metric_date)
        lead = alerts_repo.lead_of(active)
        links = Links(
            alert_url=f"{base}/alerts/{target.alert_id}",
            campaign_url=f"{base}/campaigns/{target.campaign_id}?metric={lead.metric.value}",
            mute_url=f"{base}/campaigns/{target.campaign_id}?mute=1",
            settings_url=f"{base}/settings",
        )
        return alerts_repo.build_render_context(
            session,
            account_id=target.account_id,
            campaign_id=target.campaign_id,
            campaign_name=target.campaign_name,
            day=target.metric_date,
            active=active,
            links=links,
            update=target.is_update,
        )

    def _finish(
        self,
        run_id: uuid.UUID,
        status: str,
        *,
        notifications_sent: int = 0,
        notifications_failed: int = 0,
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
                notifications_failed=notifications_failed,
                error_code=error_code,
                error_message=error_message,
            )

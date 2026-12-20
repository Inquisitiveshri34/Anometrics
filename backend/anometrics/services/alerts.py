"""Alert list and detail reads (api-design §6.5). Every query is filtered by the caller's scope."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime

from sqlalchemy.orm import Session

from anometrics.alerts.workflow import can_transition
from anometrics.core.clock import Clock
from anometrics.core.errors import AnometricsError
from anometrics.core.formatting import format_count, format_money, format_percent
from anometrics.core.money import round_money
from anometrics.repositories import alerts as alerts_repo
from anometrics.repositories import metrics as metrics_repo
from anometrics.repositories import mutes as mutes_repo
from anometrics.repositories import notifications as notifications_repo
from anometrics.repositories.alerts import AlertFilters, AnomalyRow
from anometrics.services.dashboard import NotFoundError

_CURRENCY_METRICS = {"cost", "cpc", "cpa"}
_RATIO_METRICS = {"ctr", "cvr"}

__all__ = [
    "AlertFilters",
    "BulkResult",
    "InvalidStatusTransitionError",
    "bulk_change_status",
    "end_mute",
    "list_notifications",
    "mark_notification_read",
    "mute_campaign",
    "unread_count",
    "change_status",
    "get_alert",
    "list_alerts",
    "mask_email",
]


# -- view models (plain data; the API layer maps them to response schemas) -----------------------


@dataclass(frozen=True, slots=True)
class RefView:
    id: uuid.UUID
    name: str


@dataclass(frozen=True, slots=True)
class AlertItemView:
    id: uuid.UUID
    account: RefView
    campaign: RefView
    metric_date: date
    severity: str
    status: str
    headline: str
    anomaly_count: int
    is_muted: bool
    created_at: datetime


@dataclass(frozen=True, slots=True)
class AnomalyView:
    metric: str
    direction: str
    rule: str
    method: str
    observed: float
    observed_display: str
    baseline: float
    baseline_display: str
    spread: float
    spread_effective: float
    z_score: float
    ratio: float | None
    threshold: float
    window_start: date
    window_end: date
    baseline_days: int
    severity: str
    status: str


@dataclass(frozen=True, slots=True)
class EventView:
    type: str
    at: datetime
    user: str | None
    from_value: str | None
    to_value: str | None
    note: str | None


@dataclass(frozen=True, slots=True)
class NotificationView:
    channel: str
    recipient: str
    status: str
    sent_at: datetime | None
    severity: str


@dataclass(frozen=True, slots=True)
class AlertDetailView(AlertItemView):
    what_to_check: str
    anomalies: list[AnomalyView] = field(default_factory=list)
    events: list[EventView] = field(default_factory=list)
    notifications: list[NotificationView] = field(default_factory=list)


# -- helpers -------------------------------------------------------------------------------------


def mask_email(email: str) -> str:
    """`meera@example.com` -> `m***@example.com`; the domain stays, the name is hidden."""
    name, at, domain = email.partition("@")
    if not at:
        return "***"
    return f"{name[:1]}***@{domain}"


def _display(metric: str, number: float, currency: str) -> str:
    if metric in _CURRENCY_METRICS:
        return format_money(number, currency)
    if metric in _RATIO_METRICS:
        return format_percent(number)
    return format_count(number)


def _item(row: alerts_repo.AlertRow) -> AlertItemView:
    return AlertItemView(
        id=row.id,
        account=RefView(row.account_id, row.account_name),
        campaign=RefView(row.campaign_id, row.campaign_name),
        metric_date=row.metric_date,
        severity=row.severity,
        status=row.status,
        headline=row.headline,
        anomaly_count=row.anomaly_count,
        is_muted=row.is_muted,
        created_at=row.created_at,
    )


def _anomaly(row: AnomalyRow, currency: str) -> AnomalyView:
    def edge(number: float) -> float:
        """Money is rounded to the currency's minor unit at the API boundary (#14)."""
        return round_money(number, currency) if row.metric in _CURRENCY_METRICS else number

    return AnomalyView(
        metric=row.metric,
        direction=row.direction,
        rule=row.rule,
        method=row.method,
        observed=edge(row.observed),
        observed_display=_display(row.metric, row.observed, currency),
        baseline=edge(row.baseline),
        baseline_display=_display(row.metric, row.baseline, currency),
        spread=edge(row.spread),
        spread_effective=edge(row.spread_effective),
        z_score=row.z_score,
        ratio=row.ratio,
        threshold=row.threshold,
        window_start=row.window_start,
        window_end=row.window_end,
        baseline_days=row.baseline_days,
        severity=row.severity,
        status=row.status,
    )


# -- reads ---------------------------------------------------------------------------------------


def list_alerts(
    session: Session,
    scope: Sequence[uuid.UUID],
    filters: AlertFilters,
    sort: str,
    *,
    page: int,
    page_size: int,
) -> tuple[list[AlertItemView], int]:
    rows, total = alerts_repo.list_alerts(
        session, scope, filters, sort, limit=page_size, offset=(page - 1) * page_size
    )
    return [_item(row) for row in rows], total


def get_alert(session: Session, scope: Sequence[uuid.UUID], alert_id: uuid.UUID) -> AlertDetailView:
    """Out-of-scope and unknown ids look the same: 404."""
    row = alerts_repo.get_alert(session, scope, alert_id)
    if row is None:
        raise NotFoundError("alert")
    item = _item(row)
    return AlertDetailView(
        **{name: getattr(item, name) for name in AlertItemView.__slots__},
        what_to_check=row.what_to_check,
        anomalies=[
            _anomaly(a, row.currency_code) for a in alerts_repo.load_anomalies(session, alert_id)
        ],
        events=[
            EventView(
                type=e.event_type,
                at=e.created_at,
                user=None if e.user_email is None else mask_email(e.user_email),
                from_value=e.from_value,
                to_value=e.to_value,
                note=e.note,
            )
            for e in alerts_repo.load_events(session, alert_id)
        ],
        notifications=[
            NotificationView(
                channel=n.channel,
                # Never expose a full address; in-app rows hold a user id, so show the user instead.
                recipient=mask_email(n.recipient if n.channel == "email" else n.user_email or ""),
                status=n.status,
                sent_at=n.sent_at,
                severity=n.severity,
            )
            for n in alerts_repo.load_notifications(session, alert_id)
        ],
    )


# -- status workflow (FR-11) ---------------------------------------------------------------------


class InvalidStatusTransitionError(AnometricsError):
    code = "INVALID_STATUS_TRANSITION"


@dataclass(frozen=True, slots=True)
class BulkResult:
    updated: list[uuid.UUID]
    failed: list[tuple[uuid.UUID, str]]


def _apply_status(
    session: Session,
    scope: Sequence[uuid.UUID],
    alert_id: uuid.UUID,
    status: str,
    note: str | None,
    user_id: uuid.UUID,
    clock: Clock,
) -> None:
    current = alerts_repo.lock_alert_status(session, scope, alert_id)
    if current is None:
        raise NotFoundError("alert")
    if current.status == status:
        return  # idempotent: the same target status changes nothing and adds no event
    if not can_transition(current.status, status):
        raise InvalidStatusTransitionError(
            f"An alert that is {current.status.replace('_', ' ')} cannot become "
            f"{status.replace('_', ' ')}."
        )
    alerts_repo.change_status(
        session,
        alert_id,
        from_status=current.status,
        to_status=status,
        user_id=user_id,
        note=note,
        at=clock.now(),
    )


def change_status(
    session: Session,
    scope: Sequence[uuid.UUID],
    alert_id: uuid.UUID,
    status: str,
    note: str | None,
    *,
    user_id: uuid.UUID,
    clock: Clock,
) -> AlertDetailView:
    _apply_status(session, scope, alert_id, status, note, user_id, clock)
    session.commit()
    return get_alert(session, scope, alert_id)


def bulk_change_status(
    session: Session,
    scope: Sequence[uuid.UUID],
    alert_ids: Sequence[uuid.UUID],
    status: str,
    note: str | None,
    *,
    user_id: uuid.UUID,
    clock: Clock,
) -> BulkResult:
    """Each alert is its own savepoint: one failure never blocks the others."""
    updated: list[uuid.UUID] = []
    failed: list[tuple[uuid.UUID, str]] = []
    for alert_id in dict.fromkeys(alert_ids):
        try:
            with session.begin_nested():
                _apply_status(session, scope, alert_id, status, note, user_id, clock)
        except AnometricsError as exc:
            failed.append((alert_id, exc.code))
        else:
            updated.append(alert_id)
    session.commit()
    return BulkResult(updated, failed)


# -- campaign mutes (FR-21) ----------------------------------------------------------------------


def mute_campaign(
    session: Session,
    scope: Sequence[uuid.UUID],
    campaign_id: uuid.UUID,
    days: int,
    reason: str | None,
    *,
    user_id: uuid.UUID,
) -> mutes_repo.MuteRow:
    if metrics_repo.get_campaign_detail(session, scope, campaign_id) is None:
        raise NotFoundError("campaign")
    mute = mutes_repo.create(session, campaign_id, user_id=user_id, days=days, reason=reason)
    session.commit()
    return mute


def end_mute(
    session: Session,
    scope: Sequence[uuid.UUID],
    campaign_id: uuid.UUID,
    mute_id: uuid.UUID,
) -> None:
    if metrics_repo.get_campaign_detail(session, scope, campaign_id) is None:
        raise NotFoundError("campaign")
    if not mutes_repo.end(session, campaign_id, mute_id):
        raise NotFoundError("mute")
    session.commit()


# -- in-app notifications (FR-24) ----------------------------------------------------------------


def list_notifications(
    session: Session,
    scope: Sequence[uuid.UUID],
    user_id: uuid.UUID,
    *,
    unread: bool,
    page: int,
    page_size: int,
) -> tuple[list[notifications_repo.InAppRow], int]:
    return notifications_repo.list_in_app(
        session, user_id, scope, unread=unread, limit=page_size, offset=(page - 1) * page_size
    )


def unread_count(session: Session, scope: Sequence[uuid.UUID], user_id: uuid.UUID) -> int:
    return notifications_repo.unread_count(session, user_id, scope)


def mark_notification_read(
    session: Session,
    scope: Sequence[uuid.UUID],
    user_id: uuid.UUID,
    notification_id: uuid.UUID,
    *,
    clock: Clock,
) -> None:
    """Someone else's notification looks the same as an unknown one: 404."""
    if not notifications_repo.mark_read(session, user_id, scope, notification_id, clock.now()):
        raise NotFoundError("notification")
    session.commit()

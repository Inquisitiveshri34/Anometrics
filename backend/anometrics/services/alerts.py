"""Alert list and detail reads (api-design §6.5). Every query is filtered by the caller's scope."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime

from sqlalchemy.orm import Session

from anometrics.core.formatting import format_count, format_money, format_percent
from anometrics.repositories import alerts as alerts_repo
from anometrics.repositories.alerts import AlertFilters, AnomalyRow
from anometrics.services.dashboard import NotFoundError

_CURRENCY_METRICS = {"cost", "cpc", "cpa"}
_RATIO_METRICS = {"ctr", "cvr"}

__all__ = ["AlertFilters", "get_alert", "list_alerts", "mask_email"]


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
    return AnomalyView(
        metric=row.metric,
        direction=row.direction,
        rule=row.rule,
        method=row.method,
        observed=row.observed,
        observed_display=_display(row.metric, row.observed, currency),
        baseline=row.baseline,
        baseline_display=_display(row.metric, row.baseline, currency),
        spread=row.spread,
        spread_effective=row.spread_effective,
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
            )
            for n in alerts_repo.load_notifications(session, alert_id)
        ],
    )

"""One alert per `(campaign, date)`: upsert, regroup, events (database-design §3.11–3.12)."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from anometrics.alerts.grouping import (
    SEVERITY_RANK,
    group_members,
    headline_anomaly,
    max_severity,
    should_notify,
)
from anometrics.alerts.templates import context as tpl
from anometrics.alerts.templates.render import render_alert
from anometrics.detect.types import Direction, Metric, Rule, Severity
from anometrics.repositories.anomalies import CampaignRecord


@dataclass(frozen=True, slots=True)
class ActiveAnomaly:
    id: uuid.UUID
    metric: Metric
    severity: Severity
    direction: Direction
    rule: Rule
    observed: float
    baseline: float
    ratio: float | None
    alert_id: uuid.UUID | None
    method: str
    spread_effective: float
    z_score: float
    threshold: float
    window_start: date
    window_end: date
    baseline_days: int

    @property
    def view(self) -> tpl.AnomalyView:
        """The anomaly as the (pure) alert templates want it; `clicks_on_day` is filled later."""
        return tpl.AnomalyView(
            metric=self.metric.value,
            direction=self.direction.value,
            rule=self.rule.value,
            method=self.method,
            observed=self.observed,
            baseline=self.baseline,
            spread_effective=self.spread_effective,
            z_score=self.z_score,
            ratio=self.ratio,
            threshold=self.threshold,
            window_start=self.window_start,
            window_end=self.window_end,
            baseline_days=self.baseline_days,
            severity=self.severity.value,
        )


@dataclass(frozen=True, slots=True)
class AlertSync:
    """What happened to the alert of one `(campaign, date)` during a detect run."""

    alert_id: uuid.UUID | None
    created: bool = False
    retracted: bool = False
    previous_severity: Severity | None = None  # None: new, reopened or no alert
    severity: Severity | None = None
    is_muted: bool = False

    @property
    def needs_notification(self) -> bool:
        return (
            self.alert_id is not None
            and self.severity is not None
            and not self.retracted
            and should_notify(self.previous_severity, self.severity)
        )


def is_campaign_muted(session: Session, campaign_id: uuid.UUID, at: datetime) -> bool:
    return bool(
        session.execute(
            text(
                "SELECT EXISTS (SELECT 1 FROM campaign_mutes "
                "WHERE campaign_id = :c AND starts_at <= :at AND ends_at > :at)"
            ),
            {"c": campaign_id, "at": at},
        ).scalar()
    )


def _load_active(session: Session, campaign_id: uuid.UUID, day: date) -> list[ActiveAnomaly]:
    """The active anomalies that belong to the alert of this day (see `group_members`)."""
    return group_members(_load_all_active(session, campaign_id, day))


def _load_all_active(session: Session, campaign_id: uuid.UUID, day: date) -> list[ActiveAnomaly]:
    rows = session.execute(
        text(
            "SELECT id, metric, severity, direction, rule, observed, baseline, ratio, alert_id, "
            "  method, spread_effective, z_score, threshold, window_start, window_end, "
            "  baseline_days "
            "FROM anomalies WHERE campaign_id = :c AND metric_date = :d AND status = 'active' "
            "ORDER BY metric"
        ),
        {"c": campaign_id, "d": day},
    ).all()
    return [
        ActiveAnomaly(
            id=row[0],
            metric=Metric(row[1]),
            severity=Severity(row[2]),
            direction=Direction(row[3]),
            rule=Rule(row[4]),
            observed=float(row[5]),
            baseline=float(row[6]),
            ratio=None if row[7] is None else float(row[7]),
            alert_id=row[8],
            method=row[9],
            spread_effective=float(row[10]),
            z_score=float(row[11]),
            threshold=float(row[12]),
            window_start=row[13],
            window_end=row[14],
            baseline_days=int(row[15]),
        )
        for row in rows
    ]


# A replay passes the simulated time as `:at`; live runs pass NULL and get the database clock.
_NOW = "COALESCE(CAST(:at AS timestamptz), now())"
# The stored text does not use links; the email renderer gets the real ones from the notify job.
_NO_LINKS = tpl.Links(alert_url="", campaign_url="", mute_url="", settings_url="")
_PERSISTENCE_LOOKBACK_DAYS = 30


def _persistent_days(
    session: Session, campaign_id: uuid.UUID, metric: Metric, direction: Direction, day: date
) -> int:
    """How many days in a row (today included) this metric was flagged in this direction.

    Returned only when the change was already flagged on the 2 days before `day` or more
    (spec §6 "Persistent change"); otherwise 0.
    """
    rows = session.execute(
        text(
            "SELECT metric_date FROM anomalies WHERE campaign_id = :c AND metric = :m "
            "AND direction = :dir AND status = 'active' AND metric_date < :d "
            "AND metric_date >= :since ORDER BY metric_date DESC"
        ),
        {
            "c": campaign_id,
            "m": metric.value,
            "dir": direction.value,
            "d": day,
            "since": day - timedelta(days=_PERSISTENCE_LOOKBACK_DAYS),
        },
    ).all()
    streak = 0
    expected = day - timedelta(days=1)
    for (flagged,) in rows:
        if flagged != expected:
            break
        streak += 1
        expected -= timedelta(days=1)
    return streak + 1 if streak >= 2 else 0


def load_active_anomalies(
    session: Session, campaign_id: uuid.UUID, day: date
) -> list[ActiveAnomaly]:
    """The active anomalies of `(campaign, day)`, in metric order."""
    return _load_active(session, campaign_id, day)


def lead_of(active: list[ActiveAnomaly]) -> ActiveAnomaly:
    """The anomaly that leads the alert (highest severity, then metric priority)."""
    return headline_anomaly(active)


def build_render_context(
    session: Session,
    *,
    account_id: uuid.UUID,
    campaign_id: uuid.UUID,
    campaign_name: str,
    day: date,
    active: list[ActiveAnomaly],
    links: tpl.Links = _NO_LINKS,
    update: bool = False,
) -> tpl.RenderContext:
    """Everything `render_alert` needs for the alert of `active` (one query each for the
    account, the day's clicks and the persistence streak)."""
    account = session.execute(
        text("SELECT name, currency_code FROM accounts WHERE id = :a"), {"a": account_id}
    ).one()
    clicks = session.execute(
        text("SELECT clicks FROM daily_metrics WHERE campaign_id = :c AND metric_date = :d"),
        {"c": campaign_id, "d": day},
    ).scalar()
    lead = headline_anomaly(active)
    return tpl.RenderContext(
        account_name=account[0],
        currency_code=account[1],
        campaign_name=campaign_name,
        metric_date=day,
        anomalies=tuple(
            replace(a.view, clicks_on_day=None if clicks is None else float(clicks)) for a in active
        ),
        links=links,
        persistent_days=_persistent_days(session, campaign_id, lead.metric, lead.direction, day),
        update=update,
    )


def render_stored_text(
    session: Session, campaign: CampaignRecord, day: date, active: list[ActiveAnomaly]
) -> tuple[Severity, ActiveAnomaly, str, str]:
    """Severity, headline anomaly, headline and what-to-check for the alert of `active`."""
    context = build_render_context(
        session,
        account_id=campaign.account_id,
        campaign_id=campaign.id,
        campaign_name=campaign.name,
        day=day,
        active=active,
    )
    rendered = render_alert(context)
    return max_severity(active), headline_anomaly(active), rendered.headline, rendered.what_to_check


def _event(
    session: Session,
    alert_id: uuid.UUID,
    event_type: str,
    from_value: str | None = None,
    to_value: str | None = None,
    at: datetime | None = None,
) -> None:
    session.execute(
        text(
            "INSERT INTO alert_events (alert_id, event_type, from_value, to_value, created_at) "
            "VALUES (:a, :t, :f, :v, " + _NOW + ")"
        ),
        {"a": alert_id, "t": event_type, "f": from_value, "v": to_value, "at": at},
    )


def sync_alert(
    session: Session,
    campaign: CampaignRecord,
    metric_date: date,
    *,
    changed_anomaly_ids: set[uuid.UUID],
    muted_now: bool,
    at: datetime | None = None,
) -> AlertSync:
    """Bring the alert of `(campaign, metric_date)` in line with its active anomalies.

    `changed_anomaly_ids` are the anomalies created or reactivated by this run; they produce
    `anomaly_added` events on an alert that already existed. Calling this again with nothing
    changed writes nothing. `at` is the simulated time of a replay (`--as-of`); without it the
    database clock stamps everything.
    """
    everything = _load_all_active(session, campaign.id, metric_date)
    active = group_members(everything)
    left_out = [a.id for a in everything if a not in active and a.alert_id is not None]
    if left_out:  # ratio evidence whose anchor went away no longer belongs to the alert
        session.execute(
            text("UPDATE anomalies SET alert_id = NULL WHERE id = ANY(:ids)"), {"ids": left_out}
        )
    existing = session.execute(
        text(
            "SELECT id, severity, status FROM alerts "
            "WHERE campaign_id = :c AND metric_date = :d FOR UPDATE"
        ),
        {"c": campaign.id, "d": metric_date},
    ).first()

    if not active:
        if existing is None or existing[2] == "retracted":
            return AlertSync(alert_id=None)  # nothing to retract
        session.execute(
            text(
                "UPDATE alerts SET status = 'retracted', "
                "  status_changed_at = " + _NOW + ", updated_at = " + _NOW + " WHERE id = :id"
            ),
            {"id": existing[0], "at": at},
        )
        _event(session, existing[0], "retracted", existing[2], "retracted", at=at)
        return AlertSync(alert_id=existing[0], retracted=True)

    severity, lead, text_headline, what_to_check = render_stored_text(
        session, campaign, metric_date, active
    )

    if existing is None:
        alert_id = session.execute(
            text(
                "INSERT INTO alerts (account_id, campaign_id, metric_date, severity, "
                "  headline_metric, headline, what_to_check, status, is_muted, created_at, "
                "  updated_at, status_changed_at) "
                "VALUES (:acc, :c, :d, :sev, :hm, :h, :w, 'open', :muted, "
                "  " + _NOW + ", " + _NOW + ", " + _NOW + ") RETURNING id"
            ),
            {
                "acc": campaign.account_id,
                "c": campaign.id,
                "d": metric_date,
                "sev": severity.value,
                "hm": lead.metric.value,
                "h": text_headline,
                "w": what_to_check,
                "muted": muted_now,
                "at": at,
            },
        ).scalar_one()
        _event(session, alert_id, "created", None, severity.value, at=at)
        if muted_now:
            _event(session, alert_id, "muted", at=at)
        _attach(session, alert_id, active)
        return AlertSync(alert_id=alert_id, created=True, severity=severity, is_muted=muted_now)

    alert_id, stored_severity, stored_status = existing
    previous: Severity | None = Severity(stored_severity)
    if stored_status == "retracted":
        # Its anomalies are back: reopen, and treat it like a new alert for notifying.
        session.execute(
            text(
                "UPDATE alerts SET status = 'open', "
                "  status_changed_at = " + _NOW + ", updated_at = " + _NOW + " WHERE id = :id"
            ),
            {"id": alert_id, "at": at},
        )
        _event(session, alert_id, "status_changed", "retracted", "open", at=at)
        previous = None

    for anomaly in active:
        if anomaly.id in changed_anomaly_ids:
            _event(session, alert_id, "anomaly_added", None, anomaly.metric.value, at=at)
    if previous is not None and SEVERITY_RANK[severity] > SEVERITY_RANK[previous]:
        _event(session, alert_id, "severity_increased", previous.value, severity.value, at=at)

    if muted_now and not _is_flagged_muted(session, alert_id):
        session.execute(
            text("UPDATE alerts SET is_muted = true, updated_at = " + _NOW + " WHERE id = :id"),
            {"id": alert_id, "at": at},
        )
        _event(session, alert_id, "muted", at=at)

    session.execute(
        text(
            "UPDATE alerts SET severity = :sev, headline_metric = :hm, headline = :h, "
            "  what_to_check = :w, updated_at = " + _NOW + " "
            "WHERE id = :id AND (severity, headline_metric, headline, what_to_check) "
            "  IS DISTINCT FROM (CAST(:sev AS text), CAST(:hm AS text), CAST(:h AS text), "
            "  CAST(:w AS text))"
        ),
        {
            "id": alert_id,
            "sev": severity.value,
            "hm": lead.metric.value,
            "h": text_headline,
            "w": what_to_check,
            "at": at,
        },
    )
    _attach(session, alert_id, active)
    return AlertSync(
        alert_id=alert_id,
        previous_severity=previous,
        severity=severity,
        is_muted=muted_now,
    )


def _is_flagged_muted(session: Session, alert_id: uuid.UUID) -> bool:
    return bool(
        session.execute(
            text("SELECT is_muted FROM alerts WHERE id = :id"), {"id": alert_id}
        ).scalar()
    )


def _attach(session: Session, alert_id: uuid.UUID, active: list[ActiveAnomaly]) -> None:
    stray = [a.id for a in active if a.alert_id != alert_id]
    if stray:
        session.execute(
            text("UPDATE anomalies SET alert_id = :alert WHERE id = ANY(:ids)"),
            {"alert": alert_id, "ids": stray},
        )


# -- Reads for the alert API (database-design §6.3) ----------------------------------------------


@dataclass(frozen=True, slots=True)
class AlertRow:
    id: uuid.UUID
    account_id: uuid.UUID
    account_name: str
    currency_code: str
    campaign_id: uuid.UUID
    campaign_name: str
    metric_date: date
    severity: str
    status: str
    headline: str
    what_to_check: str
    anomaly_count: int
    is_muted: bool
    created_at: datetime


@dataclass(frozen=True, slots=True)
class AnomalyRow:
    metric: str
    direction: str
    rule: str
    method: str
    observed: float
    baseline: float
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
class EventRow:
    event_type: str
    created_at: datetime
    user_email: str | None
    from_value: str | None
    to_value: str | None
    note: str | None


@dataclass(frozen=True, slots=True)
class NotificationRow:
    channel: str
    recipient: str
    user_email: str | None
    status: str
    sent_at: datetime | None
    severity: str  # the alert's severity when this notification was made (updates differ)


@dataclass(frozen=True, slots=True)
class AlertFilters:
    account_ids: Sequence[uuid.UUID] = ()
    campaign_id: uuid.UUID | None = None
    metrics: Sequence[str] = ()
    severities: Sequence[str] = ()
    statuses: Sequence[str] = ()  # empty: every status except `retracted`
    start: date | None = None
    end: date | None = None
    muted: bool | None = None


# Sort keys are whitelisted: the value is spliced into the SQL, never taken from the caller.
_SORTS = {
    "-metric_date": "a.metric_date DESC, a.created_at DESC, a.id",
    "severity": (
        "CASE a.severity WHEN 'critical' THEN 0 WHEN 'warning' THEN 1 ELSE 2 END, "
        "a.created_at DESC, a.id"
    ),
    "-created_at": "a.created_at DESC, a.id",
}

_ALERT_SELECT = (
    "SELECT a.id, a.account_id, acc.name, acc.currency_code, a.campaign_id, c.name, "
    "  a.metric_date, a.severity, a.status, a.headline, a.what_to_check, "
    "  (SELECT count(*) FROM anomalies n WHERE n.alert_id = a.id AND n.status = 'active'), "
    "  a.is_muted, a.created_at "
    "FROM alerts a "
    "JOIN accounts acc ON acc.id = a.account_id "
    "JOIN campaigns c ON c.id = a.campaign_id "
)


def _filter_sql(scope: Sequence[uuid.UUID], filters: AlertFilters) -> tuple[str, dict[str, Any]]:
    clauses = ["a.account_id = ANY(:scope)"]
    params: dict[str, Any] = {"scope": list(scope)}
    if filters.account_ids:
        clauses.append("a.account_id = ANY(:account_ids)")
        params["account_ids"] = list(filters.account_ids)
    if filters.campaign_id is not None:
        clauses.append("a.campaign_id = :campaign_id")
        params["campaign_id"] = filters.campaign_id
    if filters.metrics:
        clauses.append(
            "EXISTS (SELECT 1 FROM anomalies m WHERE m.alert_id = a.id "
            "AND m.status = 'active' AND m.metric = ANY(:metrics))"
        )
        params["metrics"] = list(filters.metrics)
    if filters.severities:
        clauses.append("a.severity = ANY(:severities)")
        params["severities"] = list(filters.severities)
    if filters.statuses:
        clauses.append("a.status = ANY(:statuses)")
        params["statuses"] = list(filters.statuses)
    else:
        clauses.append("a.status <> 'retracted'")
    if filters.start is not None:
        clauses.append("a.metric_date >= :start")
        params["start"] = filters.start
    if filters.end is not None:
        clauses.append("a.metric_date <= :end")
        params["end"] = filters.end
    if filters.muted is not None:
        clauses.append("a.is_muted = :muted")
        params["muted"] = filters.muted
    return " WHERE " + " AND ".join(clauses), params


def list_alerts(
    session: Session,
    scope: Sequence[uuid.UUID],
    filters: AlertFilters,
    sort: str,
    *,
    limit: int,
    offset: int,
) -> tuple[list[AlertRow], int]:
    where, params = _filter_sql(scope, filters)
    total = session.execute(text("SELECT count(*) FROM alerts a" + where), params).scalar_one()
    rows = session.execute(
        text(_ALERT_SELECT + where + " ORDER BY " + _SORTS[sort] + " LIMIT :limit OFFSET :offset"),
        {**params, "limit": limit, "offset": offset},
    ).all()
    return [AlertRow(*row) for row in rows], int(total)


def get_alert(session: Session, scope: Sequence[uuid.UUID], alert_id: uuid.UUID) -> AlertRow | None:
    row = session.execute(
        text(_ALERT_SELECT + "WHERE a.id = :id AND a.account_id = ANY(:scope)"),
        {"id": alert_id, "scope": list(scope)},
    ).first()
    return AlertRow(*row) if row else None


def load_anomalies(session: Session, alert_id: uuid.UUID) -> list[AnomalyRow]:
    """Active anomalies first, then retracted ones; each by severity, then spec metric order."""
    rows = session.execute(
        text(
            "SELECT metric, direction, rule, method, observed, baseline, spread, spread_effective, "
            "  z_score, ratio, threshold, window_start, window_end, baseline_days, severity, "
            "  status "
            "FROM anomalies WHERE alert_id = :id "
            "ORDER BY (status = 'active') DESC, "
            "  CASE severity WHEN 'critical' THEN 0 WHEN 'warning' THEN 1 ELSE 2 END, "
            "  CASE metric WHEN 'cost' THEN 0 WHEN 'conversions' THEN 1 WHEN 'clicks' THEN 2 "
            "    WHEN 'impressions' THEN 3 WHEN 'ctr' THEN 4 WHEN 'cpc' THEN 5 WHEN 'cvr' THEN 6 "
            "    WHEN 'cpa' THEN 7 ELSE 8 END"
        ),
        {"id": alert_id},
    ).all()
    return [
        AnomalyRow(
            metric=row[0],
            direction=row[1],
            rule=row[2],
            method=row[3],
            observed=float(row[4]),
            baseline=float(row[5]),
            spread=float(row[6]),
            spread_effective=float(row[7]),
            z_score=float(row[8]),
            ratio=None if row[9] is None else float(row[9]),
            threshold=float(row[10]),
            window_start=row[11],
            window_end=row[12],
            baseline_days=int(row[13]),
            severity=row[14],
            status=row[15],
        )
        for row in rows
    ]


def load_events(session: Session, alert_id: uuid.UUID) -> list[EventRow]:
    rows = session.execute(
        text(
            "SELECT e.event_type, e.created_at, u.email, e.from_value, e.to_value, e.note "
            "FROM alert_events e LEFT JOIN users u ON u.id = e.user_id "
            "WHERE e.alert_id = :id ORDER BY e.created_at, e.id"
        ),
        {"id": alert_id},
    ).all()
    return [EventRow(*row) for row in rows]


def load_notifications(session: Session, alert_id: uuid.UUID) -> list[NotificationRow]:
    rows = session.execute(
        text(
            "SELECT n.channel, n.recipient, u.email, n.status, n.sent_at, n.alert_severity "
            "FROM notifications n LEFT JOIN users u ON u.id = n.user_id "
            "WHERE n.alert_id = :id ORDER BY n.created_at, n.id"
        ),
        {"id": alert_id},
    ).all()
    return [NotificationRow(*row) for row in rows]


def count_all(session: Session) -> int:
    """Number of rows in `alerts`, whatever their state."""
    return int(session.execute(text("SELECT count(*) FROM alerts")).scalar_one())


# -- Status workflow (FR-11) -----------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class StatusRow:
    id: uuid.UUID
    status: str
    status_note: str | None


def lock_alert_status(
    session: Session, scope: Sequence[uuid.UUID], alert_id: uuid.UUID
) -> StatusRow | None:
    """The alert's current status, row-locked; None when unknown or outside the scope."""
    row = session.execute(
        text(
            "SELECT id, status, status_note FROM alerts "
            "WHERE id = :id AND account_id = ANY(:scope) FOR UPDATE"
        ),
        {"id": alert_id, "scope": list(scope)},
    ).first()
    return StatusRow(*row) if row else None


def change_status(
    session: Session,
    alert_id: uuid.UUID,
    *,
    from_status: str,
    to_status: str,
    user_id: uuid.UUID,
    note: str | None,
    at: datetime,
) -> None:
    session.execute(
        text(
            "UPDATE alerts SET status = :s, status_note = :n, status_changed_by = :u, "
            "  status_changed_at = :at, updated_at = :at WHERE id = :id"
        ),
        {"id": alert_id, "s": to_status, "n": note, "u": user_id, "at": at},
    )
    session.execute(
        text(
            "INSERT INTO alert_events (alert_id, event_type, from_value, to_value, user_id, note) "
            "VALUES (:a, 'status_changed', :f, :t, :u, :n)"
        ),
        {"a": alert_id, "f": from_status, "t": to_status, "u": user_id, "n": note},
    )

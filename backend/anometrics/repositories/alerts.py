"""One alert per `(campaign, date)`: upsert, regroup, events (database-design §3.11–3.12)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import text
from sqlalchemy.orm import Session

from anometrics.alerts.grouping import SEVERITY_RANK, headline_anomaly, max_severity, should_notify
from anometrics.alerts.templates.headlines import WHAT_TO_CHECK, headline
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
            and not self.is_muted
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
    rows = session.execute(
        text(
            "SELECT id, metric, severity, direction, rule, observed, baseline, ratio, alert_id "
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
        )
        for row in rows
    ]


def _event(
    session: Session,
    alert_id: uuid.UUID,
    event_type: str,
    from_value: str | None = None,
    to_value: str | None = None,
) -> None:
    session.execute(
        text(
            "INSERT INTO alert_events (alert_id, event_type, from_value, to_value) "
            "VALUES (:a, :t, :f, :v)"
        ),
        {"a": alert_id, "t": event_type, "f": from_value, "v": to_value},
    )


def sync_alert(
    session: Session,
    campaign: CampaignRecord,
    metric_date: date,
    *,
    changed_anomaly_ids: set[uuid.UUID],
    muted_now: bool,
) -> AlertSync:
    """Bring the alert of `(campaign, metric_date)` in line with its active anomalies.

    `changed_anomaly_ids` are the anomalies created or reactivated by this run; they produce
    `anomaly_added` events on an alert that already existed. Calling this again with nothing
    changed writes nothing.
    """
    active = _load_active(session, campaign.id, metric_date)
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
                "UPDATE alerts SET status = 'retracted', status_changed_at = now(), "
                "  updated_at = now() WHERE id = :id"
            ),
            {"id": existing[0]},
        )
        _event(session, existing[0], "retracted", existing[2], "retracted")
        return AlertSync(alert_id=existing[0], retracted=True)

    lead = headline_anomaly(active)
    severity = max_severity(active)
    text_headline = headline(
        metric=lead.metric,
        direction=lead.direction,
        rule=lead.rule,
        observed=lead.observed,
        baseline=lead.baseline,
        ratio=lead.ratio,
        campaign_name=campaign.name,
        metric_date=metric_date,
    )

    if existing is None:
        alert_id = session.execute(
            text(
                "INSERT INTO alerts (account_id, campaign_id, metric_date, severity, "
                "  headline_metric, headline, what_to_check, status, is_muted) "
                "VALUES (:acc, :c, :d, :sev, :hm, :h, :w, 'open', :muted) RETURNING id"
            ),
            {
                "acc": campaign.account_id,
                "c": campaign.id,
                "d": metric_date,
                "sev": severity.value,
                "hm": lead.metric.value,
                "h": text_headline,
                "w": WHAT_TO_CHECK,
                "muted": muted_now,
            },
        ).scalar_one()
        _event(session, alert_id, "created", None, severity.value)
        _attach(session, alert_id, active)
        return AlertSync(alert_id=alert_id, created=True, severity=severity, is_muted=muted_now)

    alert_id, stored_severity, stored_status = existing
    previous: Severity | None = Severity(stored_severity)
    if stored_status == "retracted":
        # Its anomalies are back: reopen, and treat it like a new alert for notifying.
        session.execute(
            text(
                "UPDATE alerts SET status = 'open', status_changed_at = now(), "
                "  updated_at = now() WHERE id = :id"
            ),
            {"id": alert_id},
        )
        _event(session, alert_id, "status_changed", "retracted", "open")
        previous = None

    for anomaly in active:
        if anomaly.id in changed_anomaly_ids:
            _event(session, alert_id, "anomaly_added", None, anomaly.metric.value)
    if previous is not None and SEVERITY_RANK[severity] > SEVERITY_RANK[previous]:
        _event(session, alert_id, "severity_increased", previous.value, severity.value)

    session.execute(
        text(
            "UPDATE alerts SET severity = :sev, headline_metric = :hm, headline = :h, "
            "  what_to_check = :w, updated_at = now() "
            "WHERE id = :id AND (severity, headline_metric, headline, what_to_check) "
            "  IS DISTINCT FROM (CAST(:sev AS text), CAST(:hm AS text), CAST(:h AS text), "
            "  CAST(:w AS text))"
        ),
        {
            "id": alert_id,
            "sev": severity.value,
            "hm": lead.metric.value,
            "h": text_headline,
            "w": WHAT_TO_CHECK,
        },
    )
    _attach(session, alert_id, active)
    return AlertSync(
        alert_id=alert_id,
        previous_severity=previous,
        severity=severity,
        is_muted=muted_now,
    )


def _attach(session: Session, alert_id: uuid.UUID, active: list[ActiveAnomaly]) -> None:
    stray = [a.id for a in active if a.alert_id != alert_id]
    if stray:
        session.execute(
            text("UPDATE anomalies SET alert_id = :alert WHERE id = ANY(:ids)"),
            {"alert": alert_id, "ids": stray},
        )

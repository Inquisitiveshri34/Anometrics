"""Series and flagged days in, anomalies out (database-design §3.10, §6.2)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import text
from sqlalchemy.orm import Session

from anometrics.detect.types import Anomaly, DayRow, Metric

# A replay passes the simulated time as `:at`; live runs pass NULL and get the database clock.
_NOW = "COALESCE(CAST(:at AS timestamptz), now())"


@dataclass(frozen=True, slots=True)
class CampaignRecord:
    id: uuid.UUID
    account_id: uuid.UUID
    name: str
    status: str
    status_changed_on: date | None
    first_active_date: date | None


@dataclass(frozen=True, slots=True)
class UpsertedAnomaly:
    id: uuid.UUID
    created: bool  # a new row
    reactivated: bool  # a retracted row that is active again


def get_campaigns(session: Session, account_id: uuid.UUID) -> list[CampaignRecord]:
    """Campaigns of the account that have shown activity (a `first_active_date`)."""
    rows = session.execute(
        text(
            "SELECT id, account_id, name, status, status_changed_on, first_active_date "
            "FROM campaigns WHERE account_id = :a AND first_active_date IS NOT NULL "
            "ORDER BY external_id"
        ),
        {"a": account_id},
    ).all()
    return [CampaignRecord(*row) for row in rows]


def load_series(session: Session, campaign_id: uuid.UUID, start: date, end: date) -> list[DayRow]:
    rows = session.execute(
        text(
            "SELECT metric_date, impressions, clicks, cost, conversions, is_filled "
            "FROM v_campaign_daily "
            "WHERE campaign_id = :c AND metric_date BETWEEN :s AND :e ORDER BY metric_date"
        ),
        {"c": campaign_id, "s": start, "e": end},
    ).all()
    return [
        DayRow(day, float(imp), float(clk), float(cost), float(conv), bool(filled))
        for day, imp, clk, cost, conv, filled in rows
    ]


def load_active_flagged(
    session: Session, campaign_id: uuid.UUID, start: date, end: date
) -> set[tuple[Metric, date]]:
    rows = session.execute(
        text(
            "SELECT metric, metric_date FROM anomalies "
            "WHERE campaign_id = :c AND status = 'active' AND metric_date BETWEEN :s AND :e"
        ),
        {"c": campaign_id, "s": start, "e": end},
    ).all()
    return {(Metric(metric), day) for metric, day in rows}


def upsert_anomaly(
    session: Session,
    campaign_id: uuid.UUID,
    anomaly: Anomaly,
    run_id: uuid.UUID,
    at: datetime | None = None,
) -> UpsertedAnomaly:
    """Insert, or refresh the row for `(campaign, date, metric)` and make it active."""
    params = {
        "campaign_id": campaign_id,
        "metric_date": anomaly.day,
        "metric": anomaly.metric.value,
        "direction": anomaly.direction.value,
        "rule": anomaly.rule.value,
        "method": anomaly.method.value,
        "observed": anomaly.observed,
        "baseline": anomaly.baseline,
        "spread": anomaly.spread,
        "spread_effective": anomaly.spread_effective,
        "z_score": anomaly.z_score,
        "ratio": anomaly.ratio,
        "threshold": anomaly.threshold,
        "window_start": anomaly.window_start,
        "window_end": anomaly.window_end,
        "baseline_days": anomaly.baseline_days,
        "severity": anomaly.severity.value,
        "run_id": run_id,
        "at": at,
    }
    existing = session.execute(
        text(
            "SELECT id, status FROM anomalies "
            "WHERE campaign_id = :campaign_id AND metric_date = :metric_date AND metric = :metric "
            "FOR UPDATE"
        ),
        params,
    ).first()
    if existing is None:
        new_id = session.execute(
            text(
                "INSERT INTO anomalies (campaign_id, metric_date, metric, direction, rule, "
                "  method, observed, baseline, spread, spread_effective, z_score, ratio, "
                "  threshold, window_start, window_end, baseline_days, severity, status, "
                "  detect_run_id, created_at, updated_at) "
                "VALUES (:campaign_id, :metric_date, :metric, :direction, :rule, :method, "
                "  :observed, :baseline, :spread, :spread_effective, :z_score, :ratio, "
                "  :threshold, :window_start, :window_end, :baseline_days, :severity, "
                "  'active', :run_id, " + _NOW + ", " + _NOW + ") RETURNING id"
            ),
            params,
        ).scalar_one()
        return UpsertedAnomaly(new_id, created=True, reactivated=False)

    anomaly_id, status = existing
    # Only touch the row when something changed, so a re-run leaves `updated_at` alone.
    session.execute(
        text(
            "UPDATE anomalies SET direction = :direction, rule = :rule, method = :method, "
            "  observed = :observed, baseline = :baseline, spread = :spread, "
            "  spread_effective = :spread_effective, z_score = :z_score, ratio = :ratio, "
            "  threshold = :threshold, window_start = :window_start, window_end = :window_end, "
            "  baseline_days = :baseline_days, severity = :severity, status = 'active', "
            "  detect_run_id = :run_id, updated_at = " + _NOW + " "
            "WHERE id = :id AND ((direction, rule, method, observed, baseline, spread, "
            "  spread_effective, z_score, ratio, threshold, window_start, window_end, "
            "  baseline_days, severity, status) IS DISTINCT FROM "
            "  (CAST(:direction AS text), CAST(:rule AS text), CAST(:method AS text), "
            "   CAST(:observed AS numeric), CAST(:baseline AS numeric), CAST(:spread AS numeric), "
            "   CAST(:spread_effective AS numeric), CAST(:z_score AS numeric), "
            "   CAST(:ratio AS numeric), CAST(:threshold AS numeric), "
            "   CAST(:window_start AS date), CAST(:window_end AS date), "
            "   CAST(:baseline_days AS smallint), CAST(:severity AS text), 'active'))"
        ),
        {**params, "id": anomaly_id},
    )
    return UpsertedAnomaly(anomaly_id, created=False, reactivated=status == "retracted")


def retract(
    session: Session,
    campaign_id: uuid.UUID,
    metric: Metric,
    day: date,
    run_id: uuid.UUID,
    at: datetime | None = None,
) -> bool:
    """Mark an active anomaly retracted; False when there was nothing active to retract."""
    result = session.execute(
        text(
            "UPDATE anomalies SET status = 'retracted', detect_run_id = :run, "
            "  updated_at = " + _NOW + " "
            "WHERE campaign_id = :c AND metric_date = :d AND metric = :m AND status = 'active'"
        ),
        {"c": campaign_id, "d": day, "m": metric.value, "run": run_id, "at": at},
    )
    return bool(getattr(result, "rowcount", 0))


def count_all(session: Session) -> int:
    """Number of rows in `anomalies`, whatever their state."""
    return int(session.execute(text("SELECT count(*) FROM anomalies")).scalar_one())

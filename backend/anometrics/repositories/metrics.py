"""Writes to `daily_metrics`: idempotent upsert and gap-fill (ingest only)."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import func, text, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from anometrics.db.models.metrics import DailyMetric

_CHUNK = 1000
_VALUE_COLUMNS = (
    "impressions",
    "clicks",
    "cost_micros",
    "conversions",
    "conversion_value_micros",
)


@dataclass(frozen=True, slots=True)
class MetricValues:
    campaign_id: uuid.UUID
    metric_date: date
    impressions: int
    clicks: int
    cost_micros: int
    conversions: Decimal
    conversion_value_micros: int


def upsert_daily_metrics(
    session: Session, rows: Sequence[MetricValues], run_id: uuid.UUID
) -> list[tuple[uuid.UUID, date]]:
    """Insert new rows and update changed ones; unchanged rows are not touched.

    Returns the `(campaign_id, metric_date)` pairs that were inserted or changed (dirty pairs).
    A changed row gets `revision + 1`. Pattern: database-design §3.7.
    """
    dirty: list[tuple[uuid.UUID, date]] = []
    for offset in range(0, len(rows), _CHUNK):
        values = [
            {
                "campaign_id": row.campaign_id,
                "metric_date": row.metric_date,
                "impressions": row.impressions,
                "clicks": row.clicks,
                "cost_micros": row.cost_micros,
                "conversions": row.conversions,
                "conversion_value_micros": row.conversion_value_micros,
                "is_filled": False,
                "revision": 0,
                "last_run_id": run_id,
            }
            for row in rows[offset : offset + _CHUNK]
        ]
        stmt = insert(DailyMetric).values(values)
        excluded = stmt.excluded
        existing = [getattr(DailyMetric, name) for name in _VALUE_COLUMNS]
        incoming = [getattr(excluded, name) for name in _VALUE_COLUMNS]
        returning = stmt.on_conflict_do_update(
            index_elements=[DailyMetric.campaign_id, DailyMetric.metric_date],
            set_={
                **{name: getattr(excluded, name) for name in _VALUE_COLUMNS},
                "is_filled": False,
                "revision": DailyMetric.revision + 1,
                "last_run_id": excluded.last_run_id,
                "updated_at": func.now(),
            },
            where=tuple_(*existing).is_distinct_from(tuple_(*incoming)),
        ).returning(DailyMetric.campaign_id, DailyMetric.metric_date)
        dirty.extend((campaign_id, day) for campaign_id, day in session.execute(returning).all())
    return dirty


def gap_fill(
    session: Session, account_id: uuid.UUID, start: date, end: date, run_id: uuid.UUID
) -> int:
    """Insert zero rows (`is_filled = true`) for missing days; return how many were created.

    Only `ENABLED` campaigns with a `first_active_date`, from that date on (and from
    `status_changed_on` on when the campaign changed status).
    """
    result = session.execute(
        text(
            "INSERT INTO daily_metrics (campaign_id, metric_date, impressions, clicks, "
            "  cost_micros, "
            "  conversions, conversion_value_micros, is_filled, revision, last_run_id) "
            "SELECT c.id, CAST(g.day AS date), 0, 0, 0, 0, 0, true, 0, :run_id "
            "FROM campaigns c "
            "CROSS JOIN LATERAL generate_series("
            "  CAST(GREATEST(CAST(:start AS date), c.first_active_date, "
            "    COALESCE(c.status_changed_on, CAST(:start AS date))) AS timestamp), "
            "  CAST(CAST(:end AS date) AS timestamp), interval '1 day') AS g(day) "
            "WHERE c.account_id = :account_id AND c.status = 'ENABLED' "
            "  AND c.first_active_date IS NOT NULL "
            "ON CONFLICT (campaign_id, metric_date) DO NOTHING"
        ),
        {"run_id": run_id, "start": start, "end": end, "account_id": account_id},
    )
    return int(getattr(result, "rowcount", 0) or 0)


def has_metrics(session: Session, account_id: uuid.UUID) -> bool:
    return bool(
        session.execute(
            text(
                "SELECT EXISTS (SELECT 1 FROM daily_metrics d JOIN campaigns c "
                "ON c.id = d.campaign_id WHERE c.account_id = :a)"
            ),
            {"a": account_id},
        ).scalar()
    )

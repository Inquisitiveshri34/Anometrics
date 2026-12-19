"""Metrics: idempotent upsert and gap-fill (ingest) and the dashboard read queries (API)."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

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


# -- Dashboard reads (database-design §6.1) --------------------------------------------------------


@dataclass(frozen=True, slots=True)
class AccountRow:
    id: uuid.UUID
    name: str
    source: str
    currency_code: str
    time_zone: str
    last_data_date: date | None


@dataclass(frozen=True, slots=True)
class KpiSums:
    """Totals of one period. `days` is the number of metric rows summed (0 = no data)."""

    days: int
    cost_micros: int
    clicks: int
    impressions: int
    conversions: float


@dataclass(frozen=True, slots=True)
class CampaignTotals:
    id: uuid.UUID
    name: str
    status: str
    cost_micros: int
    clicks: int
    conversions: float


@dataclass(frozen=True, slots=True)
class CampaignDetail:
    id: uuid.UUID
    account_id: uuid.UUID
    account_name: str
    name: str
    status: str
    channel_type: str | None
    first_active_date: date | None
    status_changed_on: date | None
    currency_code: str
    time_zone: str


@dataclass(frozen=True, slots=True)
class SeriesMarker:
    metric_date: date
    alert_id: uuid.UUID | None
    severity: str
    direction: str
    z_score: float


_ACCOUNT_COLUMNS = (
    "SELECT a.id, a.name, a.source, a.currency_code, a.time_zone, "
    "  (SELECT max(v.metric_date) FROM v_campaign_daily v WHERE v.account_id = a.id) "
    "FROM accounts a "
)


def all_account_ids(session: Session) -> list[uuid.UUID]:
    rows = session.execute(text("SELECT id FROM accounts WHERE is_active ORDER BY name")).all()
    return [row[0] for row in rows]


def list_accounts(
    session: Session, scope: Sequence[uuid.UUID], limit: int, offset: int
) -> tuple[list[AccountRow], int]:
    params: dict[str, Any] = {"scope": list(scope), "limit": limit, "offset": offset}
    total = session.execute(
        text("SELECT count(*) FROM accounts WHERE is_active AND id = ANY(:scope)"), params
    ).scalar_one()
    rows = session.execute(
        text(
            _ACCOUNT_COLUMNS + "WHERE a.is_active AND a.id = ANY(:scope) "
            "ORDER BY a.name, a.id LIMIT :limit OFFSET :offset"
        ),
        params,
    ).all()
    return [AccountRow(*row) for row in rows], int(total)


def get_account(
    session: Session, scope: Sequence[uuid.UUID], account_id: uuid.UUID
) -> AccountRow | None:
    row = session.execute(
        text(_ACCOUNT_COLUMNS + "WHERE a.is_active AND a.id = :id AND a.id = ANY(:scope)"),
        {"id": account_id, "scope": list(scope)},
    ).first()
    return AccountRow(*row) if row else None


def open_alert_counts_by_account(
    session: Session, account_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, dict[str, int]]:
    rows = session.execute(
        text(
            "SELECT account_id, severity, count(*) FROM alerts "
            "WHERE status = 'open' AND account_id = ANY(:ids) GROUP BY account_id, severity"
        ),
        {"ids": list(account_ids)},
    ).all()
    counts: dict[uuid.UUID, dict[str, int]] = {}
    for account_id, severity, n in rows:
        counts.setdefault(account_id, {})[severity] = int(n)
    return counts


def open_alert_counts_by_campaign(
    session: Session, campaign_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, dict[str, int]]:
    rows = session.execute(
        text(
            "SELECT campaign_id, severity, count(*) FROM alerts "
            "WHERE status = 'open' AND campaign_id = ANY(:ids) GROUP BY campaign_id, severity"
        ),
        {"ids": list(campaign_ids)},
    ).all()
    counts: dict[uuid.UUID, dict[str, int]] = {}
    for campaign_id, severity, n in rows:
        counts.setdefault(campaign_id, {})[severity] = int(n)
    return counts


def kpi_sums(session: Session, account_id: uuid.UUID, start: date, end: date) -> KpiSums:
    """Sums over the account's campaigns for `start..end`; ratios are derived from sums."""
    row = session.execute(
        text(
            "SELECT count(*), COALESCE(sum(cost_micros), 0), COALESCE(sum(clicks), 0), "
            "  COALESCE(sum(impressions), 0), COALESCE(sum(conversions), 0) "
            "FROM v_campaign_daily WHERE account_id = :a AND metric_date BETWEEN :s AND :e"
        ),
        {"a": account_id, "s": start, "e": end},
    ).one()
    return KpiSums(int(row[0]), int(row[1]), int(row[2]), int(row[3]), float(row[4]))


def campaign_totals(
    session: Session,
    account_id: uuid.UUID,
    start: date,
    end: date,
    status: str | None,
    limit: int,
    offset: int,
) -> tuple[list[CampaignTotals], int]:
    params: dict[str, Any] = {
        "a": account_id,
        "s": start,
        "e": end,
        "status": status,
        "limit": limit,
        "offset": offset,
    }
    where = "c.account_id = :a AND (CAST(:status AS text) IS NULL OR c.status = :status)"
    total = session.execute(text(f"SELECT count(*) FROM campaigns c WHERE {where}"), params)
    rows = session.execute(
        text(
            "SELECT c.id, c.name, c.status, COALESCE(sum(v.cost_micros), 0), "
            "  COALESCE(sum(v.clicks), 0), COALESCE(sum(v.conversions), 0) "
            "FROM campaigns c LEFT JOIN v_campaign_daily v "
            "  ON v.campaign_id = c.id AND v.metric_date BETWEEN :s AND :e "
            f"WHERE {where} GROUP BY c.id, c.name, c.status "
            "ORDER BY COALESCE(sum(v.cost_micros), 0) DESC, c.name, c.id "
            "LIMIT :limit OFFSET :offset"
        ),
        params,
    ).all()
    items = [CampaignTotals(r[0], r[1], r[2], int(r[3]), int(r[4]), float(r[5])) for r in rows]
    return items, int(total.scalar_one())


def get_campaign_detail(
    session: Session, scope: Sequence[uuid.UUID], campaign_id: uuid.UUID
) -> CampaignDetail | None:
    row = session.execute(
        text(
            "SELECT c.id, c.account_id, a.name, c.name, c.status, c.channel_type, "
            "  c.first_active_date, c.status_changed_on, a.currency_code, a.time_zone "
            "FROM campaigns c JOIN accounts a ON a.id = c.account_id "
            "WHERE c.id = :id AND a.id = ANY(:scope)"
        ),
        {"id": campaign_id, "scope": list(scope)},
    ).first()
    return CampaignDetail(*row) if row else None


def load_series_markers(
    session: Session, campaign_id: uuid.UUID, metric: str, start: date, end: date
) -> list[SeriesMarker]:
    """Active anomalies of one metric in a date range, for the chart markers."""
    rows = session.execute(
        text(
            "SELECT metric_date, alert_id, severity, direction, z_score FROM anomalies "
            "WHERE campaign_id = :c AND metric = :m AND status = 'active' "
            "  AND metric_date BETWEEN :s AND :e ORDER BY metric_date"
        ),
        {"c": campaign_id, "m": metric, "s": start, "e": end},
    ).all()
    return [SeriesMarker(r[0], r[1], r[2], r[3], float(r[4])) for r in rows]

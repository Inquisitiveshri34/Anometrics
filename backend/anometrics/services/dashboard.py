"""Dashboard reads: accounts, KPI cards, campaign table and the series with its baseline band.

Sums are taken in SQL and ratios are derived from the sums (never averaged per day). The
baseline band is computed with `anometrics.detect`, the same code the detect job uses, so the
chart and the alerts always agree.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from sqlalchemy.orm import Session

from anometrics.core.clock import Clock, SystemClock
from anometrics.core.errors import AnometricsError
from anometrics.core.formatting import (
    DASH,
    format_change_pct,
    format_count,
    format_money,
    format_percent,
)
from anometrics.core.money import round_money
from anometrics.core.timeutil import local_today
from anometrics.detect import (
    CampaignActivity,
    DayRow,
    DetectionSettings,
    Metric,
    SkipReason,
    centre_and_spread,
    passes_min_volume,
    select_baseline,
    spread_floor,
    value,
)
from anometrics.repositories import anomalies as anomalies_repo
from anometrics.repositories import metrics as metrics_repo
from anometrics.repositories import mutes as mutes_repo
from anometrics.repositories import settings as settings_repo

MAX_RANGE_DAYS = 400
DEFAULT_PERIOD_DAYS = 7
DEFAULT_SERIES_DAYS = 90
SEVERITIES = ("critical", "warning", "info")

_CURRENCY_METRICS = {Metric.COST, Metric.CPC, Metric.CPA}
_MONEY_KPIS = frozenset({"cost", "cpa"})
_RATIO_METRICS = {Metric.CTR, Metric.CVR}


# -- errors -------------------------------------------------------------------------------------


class NotFoundError(AnometricsError):
    """Unknown id, or an id outside the caller's account scope (never reveals which)."""

    code = "NOT_FOUND"

    def __init__(self, what: str = "record") -> None:
        super().__init__(f"We could not find that {what}.")


class InvalidRangeError(AnometricsError):
    code = "VALIDATION_FAILED"

    def __init__(self, field_name: str, message: str) -> None:
        super().__init__(message)
        self.errors = [{"field": field_name, "message": message}]


# -- view models (plain data; the API layer maps them to response schemas) -----------------------


@dataclass(frozen=True, slots=True)
class OpenAlertsView:
    critical: int = 0
    warning: int = 0
    info: int = 0


@dataclass(frozen=True, slots=True)
class AccountView:
    id: uuid.UUID
    name: str
    source: str
    currency_code: str
    time_zone: str
    open_alerts: OpenAlertsView
    last_data_date: date | None


@dataclass(frozen=True, slots=True)
class PeriodView:
    from_: date
    to: date


@dataclass(frozen=True, slots=True)
class KpiView:
    key: str
    label: str
    value: float | None
    value_display: str
    previous: float | None
    change_abs: float | None
    change_pct: float | None
    change_display: str
    direction: str
    is_good: bool


@dataclass(frozen=True, slots=True)
class KpisView:
    account_id: uuid.UUID
    period: PeriodView
    previous_period: PeriodView
    kpis: list[KpiView]


@dataclass(frozen=True, slots=True)
class CampaignRowView:
    id: uuid.UUID
    name: str
    status: str
    cost: float
    cost_display: str
    clicks: int
    conversions: float
    cpa: float | None
    cpa_display: str
    open_alerts: OpenAlertsView
    muted_until: datetime | None = None


@dataclass(frozen=True, slots=True)
class CampaignView:
    id: uuid.UUID
    account_id: uuid.UUID
    account_name: str
    name: str
    status: str
    channel_type: str | None
    first_active_date: date | None
    currency_code: str
    time_zone: str
    open_alerts: OpenAlertsView
    muted_until: datetime | None = None
    muted_mute_id: uuid.UUID | None = None


@dataclass(frozen=True, slots=True)
class SeriesSettingsView:
    method: str
    window_days: int
    threshold: float


@dataclass(frozen=True, slots=True)
class MarkerView:
    alert_id: uuid.UUID | None
    severity: str
    direction: str
    z_score: float


@dataclass(frozen=True, slots=True)
class SeriesPointView:
    date: date
    value: float | None
    is_filled: bool
    baseline: float | None
    band_low: float | None
    band_high: float | None
    anomaly: MarkerView | None


@dataclass(frozen=True, slots=True)
class SeriesView:
    campaign_id: uuid.UUID
    metric: str
    unit: str
    currency_code: str
    settings: SeriesSettingsView
    points: list[SeriesPointView] = field(default_factory=list)


# -- scope and accounts --------------------------------------------------------------------------


def _open_alerts(counts: dict[str, int] | None) -> OpenAlertsView:
    counts = counts or {}
    return OpenAlertsView(**{severity: counts.get(severity, 0) for severity in SEVERITIES})


def _account_view(row: metrics_repo.AccountRow, counts: dict[str, int] | None) -> AccountView:
    return AccountView(
        row.id,
        row.name,
        row.source,
        row.currency_code,
        row.time_zone,
        _open_alerts(counts),
        row.last_data_date,
    )


def list_accounts(
    session: Session, scope: Sequence[uuid.UUID], *, page: int, page_size: int
) -> tuple[list[AccountView], int]:
    rows, total = metrics_repo.list_accounts(
        session, scope, limit=page_size, offset=(page - 1) * page_size
    )
    counts = metrics_repo.open_alert_counts_by_account(session, [row.id for row in rows])
    return [_account_view(row, counts.get(row.id)) for row in rows], total


def _require_account(
    session: Session, scope: Sequence[uuid.UUID], account_id: uuid.UUID
) -> metrics_repo.AccountRow:
    row = metrics_repo.get_account(session, scope, account_id)
    if row is None:
        raise NotFoundError("account")
    return row


def get_account(session: Session, scope: Sequence[uuid.UUID], account_id: uuid.UUID) -> AccountView:
    row = _require_account(session, scope, account_id)
    counts = metrics_repo.open_alert_counts_by_account(session, [row.id])
    return _account_view(row, counts.get(row.id))


# -- date ranges ---------------------------------------------------------------------------------


def resolve_period(
    start: date | None,
    end: date | None,
    *,
    time_zone: str,
    clock: Clock,
    default_days: int = DEFAULT_PERIOD_DAYS,
) -> tuple[date, date]:
    """Fill in missing bounds: `to` is the last complete day in the account's time zone."""
    if end is None:
        end = local_today(time_zone, clock.now()) - timedelta(days=1)
    if start is None:
        start = end - timedelta(days=default_days - 1)
    if start > end:
        raise InvalidRangeError("from", "The start date must not be after the end date.")
    if (end - start).days + 1 > MAX_RANGE_DAYS:
        raise InvalidRangeError("from", f"The date range can be at most {MAX_RANGE_DAYS} days.")
    return start, end


# -- KPI cards -----------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _KpiSpec:
    key: str
    label: str
    higher_is_better: bool


_KPI_SPECS = (
    _KpiSpec("cost", "Spend", higher_is_better=False),
    _KpiSpec("clicks", "Clicks", higher_is_better=True),
    _KpiSpec("conversions", "Conversions", higher_is_better=True),
    _KpiSpec("cpa", "Cost per conversion", higher_is_better=False),
    _KpiSpec("ctr", "CTR", higher_is_better=True),
)


def _kpi_values(sums: metrics_repo.KpiSums) -> dict[str, float | None]:
    if sums.days == 0:
        return {spec.key: None for spec in _KPI_SPECS}  # unknown is not zero
    cost = sums.cost_micros / 1_000_000
    return {
        "cost": cost,
        "clicks": float(sums.clicks),
        "conversions": sums.conversions,
        "cpa": cost / sums.conversions if sums.conversions > 0 else None,
        "ctr": sums.clicks / sums.impressions if sums.impressions > 0 else None,
    }


def _display(key: str, number: float | None, currency: str) -> str:
    if number is None:
        return DASH
    if key in ("cost", "cpa"):
        return format_money(number, currency)
    if key == "ctr":
        return format_percent(number)
    return format_count(number)


def _kpi(spec: _KpiSpec, current: float | None, previous: float | None, currency: str) -> KpiView:
    change = None if current is None or previous is None else current - previous
    change_pct = None if change is None or previous is None or previous == 0 else change / previous
    # Money leaves the API in the currency's minor unit, never with float noise (#14). The change
    # is rounded before the direction is read, so equal amounts are "flat", not "up by 1e-12".
    out_current, out_previous, out_change = current, previous, change
    if spec.key in _MONEY_KPIS:
        out_current = None if current is None else round_money(current, currency)
        out_previous = None if previous is None else round_money(previous, currency)
        out_change = None if change is None else round_money(change, currency)
    if out_change is None or out_change == 0:
        direction = "flat"
    else:
        direction = "up" if out_change > 0 else "down"
    is_good = out_change is None or out_change == 0 or (out_change > 0) == spec.higher_is_better
    return KpiView(
        key=spec.key,
        label=spec.label,
        value=out_current,
        value_display=_display(spec.key, current, currency),
        previous=out_previous,
        change_abs=out_change,
        change_pct=change_pct,
        change_display=DASH if change_pct is None else format_change_pct(change_pct),
        direction=direction,
        is_good=is_good,
    )


def get_kpis(
    session: Session,
    scope: Sequence[uuid.UUID],
    account_id: uuid.UUID,
    start: date | None,
    end: date | None,
    *,
    clock: Clock,
) -> KpisView:
    account = _require_account(session, scope, account_id)
    start, end = resolve_period(start, end, time_zone=account.time_zone, clock=clock)
    length = (end - start).days + 1
    prev_end = start - timedelta(days=1)
    prev_start = start - timedelta(days=length)
    current = _kpi_values(metrics_repo.kpi_sums(session, account.id, start, end))
    previous = _kpi_values(metrics_repo.kpi_sums(session, account.id, prev_start, prev_end))
    return KpisView(
        account_id=account.id,
        period=PeriodView(start, end),
        previous_period=PeriodView(prev_start, prev_end),
        kpis=[
            _kpi(spec, current[spec.key], previous[spec.key], account.currency_code)
            for spec in _KPI_SPECS
        ],
    )


# -- campaigns -----------------------------------------------------------------------------------


def list_campaigns(
    session: Session,
    scope: Sequence[uuid.UUID],
    account_id: uuid.UUID,
    start: date | None,
    end: date | None,
    status: str | None,
    *,
    page: int,
    page_size: int,
    clock: Clock,
) -> tuple[list[CampaignRowView], int]:
    account = _require_account(session, scope, account_id)
    start, end = resolve_period(start, end, time_zone=account.time_zone, clock=clock)
    rows, total = metrics_repo.campaign_totals(
        session,
        account.id,
        start,
        end,
        status,
        limit=page_size,
        offset=(page - 1) * page_size,
    )
    counts = metrics_repo.open_alert_counts_by_campaign(session, [row.id for row in rows])
    muted = mutes_repo.active_by_campaign(session, [row.id for row in rows], clock.now())
    items: list[CampaignRowView] = []
    for row in rows:
        cost = row.cost_micros / 1_000_000
        cpa = cost / row.conversions if row.conversions > 0 else None
        items.append(
            CampaignRowView(
                id=row.id,
                name=row.name,
                status=row.status,
                cost=round_money(cost, account.currency_code),
                cost_display=format_money(cost, account.currency_code),
                clicks=row.clicks,
                conversions=row.conversions,
                cpa=None if cpa is None else round_money(cpa, account.currency_code),
                cpa_display=DASH if cpa is None else format_money(cpa, account.currency_code),
                open_alerts=_open_alerts(counts.get(row.id)),
                muted_until=row_mute.ends_at if (row_mute := muted.get(row.id)) else None,
            )
        )
    return items, total


def get_campaign(
    session: Session,
    scope: Sequence[uuid.UUID],
    campaign_id: uuid.UUID,
    *,
    clock: Clock | None = None,
) -> CampaignView:
    detail = metrics_repo.get_campaign_detail(session, scope, campaign_id)
    if detail is None:
        raise NotFoundError("campaign")
    counts = metrics_repo.open_alert_counts_by_campaign(session, [detail.id])
    mute = mutes_repo.active_by_campaign(session, [detail.id], (clock or SystemClock()).now()).get(
        detail.id
    )
    return CampaignView(
        id=detail.id,
        account_id=detail.account_id,
        account_name=detail.account_name,
        name=detail.name,
        status=detail.status,
        channel_type=detail.channel_type,
        first_active_date=detail.first_active_date,
        currency_code=detail.currency_code,
        time_zone=detail.time_zone,
        open_alerts=_open_alerts(counts.get(detail.id)),
        muted_until=mute.ends_at if mute else None,
        muted_mute_id=mute.id if mute else None,
    )


# -- series with baseline band -------------------------------------------------------------------


def _unit(metric: Metric) -> str:
    if metric in _CURRENCY_METRICS:
        return "currency"
    if metric in _RATIO_METRICS:
        return "ratio"
    return "count"


def get_series(
    session: Session,
    scope: Sequence[uuid.UUID],
    campaign_id: uuid.UUID,
    metric: Metric,
    start: date | None,
    end: date | None,
    *,
    clock: Clock,
) -> SeriesView:
    detail = metrics_repo.get_campaign_detail(session, scope, campaign_id)
    if detail is None:
        raise NotFoundError("campaign")
    start, end = resolve_period(
        start, end, time_zone=detail.time_zone, clock=clock, default_days=DEFAULT_SERIES_DAYS
    )
    settings = settings_repo.get_detection_settings(session, detail.account_id)
    history_start = start - timedelta(days=2 * settings.window_days)
    rows = anomalies_repo.load_series(session, detail.id, history_start, end)
    flagged = anomalies_repo.load_active_flagged(session, detail.id, history_start, end)
    markers = {
        marker.metric_date: MarkerView(
            marker.alert_id, marker.severity, marker.direction, marker.z_score
        )
        for marker in metrics_repo.load_series_markers(session, detail.id, metric.value, start, end)
    }
    activity = CampaignActivity(
        detail.first_active_date,
        detail.status_changed_on if detail.status != "ENABLED" else None,
    )

    money = _unit(metric) == "currency"

    def edge(number: float | None) -> float | None:
        """Money is rounded to the account currency's minor unit at the API boundary (#14)."""
        if number is None or not money:
            return number
        return round_money(number, detail.currency_code)

    points: list[SeriesPointView] = []
    for row in rows:
        if not start <= row.day <= end:
            continue
        baseline, low, high = _band(rows, metric, row.day, flagged, settings, activity)
        points.append(
            SeriesPointView(
                date=row.day,
                value=edge(value(row, metric)),
                is_filled=row.is_filled,
                baseline=edge(baseline),
                band_low=edge(low),
                band_high=edge(high),
                anomaly=markers.get(row.day),
            )
        )
    return SeriesView(
        campaign_id=detail.id,
        metric=metric.value,
        unit=_unit(metric),
        currency_code=detail.currency_code,
        settings=SeriesSettingsView(
            settings.method.value, settings.window_days, settings.threshold
        ),
        points=points,
    )


def _band(
    rows: Sequence[DayRow],
    metric: Metric,
    day: date,
    flagged: set[tuple[Metric, date]],
    settings: DetectionSettings,
    activity: CampaignActivity,
) -> tuple[float | None, float | None, float | None]:
    """Baseline and `baseline ± threshold × spread_effective`, or Nones when baseline is a skip."""
    window = select_baseline(rows, metric, day, flagged - {(metric, day)}, settings, activity)
    if isinstance(window, SkipReason) or not passes_min_volume(metric, window, settings):
        return None, None, None
    values = [v for r in window if (v := value(r, metric)) is not None]
    centre, spread = centre_and_spread(values, settings.method)
    effective = max(spread, spread_floor(metric, centre))
    margin = settings.threshold * effective
    return centre, centre - margin, centre + margin

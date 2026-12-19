"""Anomaly injection: one function per anomaly type (spec §6.2).

Each function changes one day's metrics in place. `step` is the 0-based index of the day inside
the anomaly and `span` the number of days it covers. Injection runs after the budget cap, so a
spike is not clipped.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from anometrics.datagen.profiles import GeneratorError


@dataclass(slots=True)
class DayMetrics:
    """One campaign-day. Money is in currency units; conversions are whole numbers."""

    metric_date: date
    impressions: int
    clicks: int
    cost: float
    conversions: int
    conversion_value: float


Params = Mapping[str, Any]


def _factor(params: Params, key: str = "factor") -> float:
    value = params.get(key)
    if isinstance(value, bool) or not isinstance(value, int | float) or value < 0:
        raise GeneratorError(f"anomaly param '{key}' is required and must be a number >= 0")
    return float(value)


def _clamp_clicks(day: DayMetrics) -> None:
    day.clicks = min(day.clicks, day.impressions)


def _scale_volume(day: DayMetrics, factor: float) -> None:
    """Impressions, clicks, cost and conversions (with their value) all move together."""
    day.impressions = round(day.impressions * factor)
    day.clicks = round(day.clicks * factor)
    day.cost *= factor
    day.conversions = round(day.conversions * factor)
    day.conversion_value *= factor
    _clamp_clicks(day)


def budget_spike(day: DayMetrics, params: Params, step: int, span: int) -> None:
    """F1: a budget typo multiplies volume and spend by `factor`."""
    _scale_volume(day, _factor(params))


def cpc_spike(day: DayMetrics, params: Params, step: int, span: int) -> None:
    """F2: a bid change multiplies CPC by `factor`; clicks stay, so cost rises."""
    day.cost *= _factor(params)


def traffic_junk(day: DayMetrics, params: Params, step: int, span: int) -> None:
    """F4: invalid traffic multiplies clicks by `factor`; conversions do not follow."""
    day.clicks = round(day.clicks * _factor(params))
    _clamp_clicks(day)


def ctr_drop(day: DayMetrics, params: Params, step: int, span: int) -> None:
    """F3: targeting expansion multiplies impressions by `factor_impr`; clicks stay."""
    day.impressions = round(day.impressions * _factor(params, "factor_impr"))
    _clamp_clicks(day)


def zero_out(day: DayMetrics, params: Params, step: int, span: int) -> None:
    """F5: a broken tag records no conversions; clicks stay."""
    day.conversions = 0
    day.conversion_value = 0.0


def conv_drop(day: DayMetrics, params: Params, step: int, span: int) -> None:
    """F6: a partial checkout problem multiplies conversions (and their value) by `factor`."""
    factor = _factor(params)
    day.conversions = round(day.conversions * factor)
    day.conversion_value *= factor


def delivery_stop(day: DayMetrics, params: Params, step: int, span: int) -> None:
    """F7: paused or budget-exhausted; all volume metrics collapse by `factor`."""
    _scale_volume(day, _factor(params))


def level_shift(day: DayMetrics, params: Params, step: int, span: int) -> None:
    """A planned budget change: volume metrics scale by `factor` (applied until the end)."""
    _scale_volume(day, _factor(params))


def gradual_drift(day: DayMetrics, params: Params, step: int, span: int) -> None:
    """F8: rising competition; CPC grows linearly to `pct_total` percent on the last day."""
    pct = params.get("pct_total")
    if isinstance(pct, bool) or not isinstance(pct, int | float):
        raise GeneratorError("anomaly param 'pct_total' is required and must be a number")
    day.cost *= 1 + (float(pct) / 100) * (step + 1) / span


INJECTORS: dict[str, Callable[[DayMetrics, Params, int, int], None]] = {
    "budget_spike": budget_spike,
    "cpc_spike": cpc_spike,
    "traffic_junk": traffic_junk,
    "ctr_drop": ctr_drop,
    "zero_out": zero_out,
    "conv_drop": conv_drop,
    "delivery_stop": delivery_stop,
    "level_shift": level_shift,
    "gradual_drift": gradual_drift,
}

# Anomaly types whose effect lasts from `start` to the end of the dataset.
PERSISTENT_TYPES = frozenset({"level_shift"})


def affected_days(anomaly: Mapping[str, Any], last_day: date) -> tuple[date, date]:
    """First and last affected day of an anomaly (persistent types run to `last_day`)."""
    start = anomaly["start"]
    if anomaly["type"] in PERSISTENT_TYPES:
        return start, last_day
    return start, start + timedelta(days=int(anomaly.get("duration_days", 1)) - 1)


def apply_anomaly(days: list[DayMetrics], anomaly: Mapping[str, Any], last_day: date) -> None:
    """Apply one manifest anomaly to a campaign's days (a list sorted by date)."""
    kind = anomaly["type"]
    injector = INJECTORS.get(kind)
    if injector is None:
        raise GeneratorError(f"anomaly {anomaly.get('id')}: unknown type '{kind}'")
    first, last = affected_days(anomaly, last_day)
    params = anomaly.get("params") or {}
    span = (last - first).days + 1
    for day in days:
        if first <= day.metric_date <= last:
            injector(day, params, (day.metric_date - first).days, span)

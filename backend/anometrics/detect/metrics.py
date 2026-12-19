"""Metric values for one day. Ratios are computed here, never stored."""

from __future__ import annotations

from anometrics.detect.types import DayRow, Metric


def _ratio(numerator: float, denominator: float) -> float | None:
    return None if denominator == 0 else numerator / denominator


def value(row: DayRow, metric: Metric) -> float | None:
    """Return the metric's value for the day, or None when a ratio is undefined."""
    match metric:
        case Metric.COST:
            return row.cost
        case Metric.CLICKS:
            return row.clicks
        case Metric.IMPRESSIONS:
            return row.impressions
        case Metric.CONVERSIONS:
            return row.conversions
        case Metric.CTR:
            return _ratio(row.clicks, row.impressions)
        case Metric.CPC:
            return _ratio(row.cost, row.clicks)
        case Metric.CVR:
            return _ratio(row.conversions, row.clicks)
        case Metric.CPA:
            return _ratio(row.cost, row.conversions)
    raise ValueError(f"unknown metric: {metric!r}")  # pragma: no cover

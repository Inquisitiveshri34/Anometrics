"""Minimum-volume rules (detection-method §5.4). Means are taken over the baseline window."""

from __future__ import annotations

from collections.abc import Sequence

from anometrics.detect.types import DayRow, DetectionSettings, Metric


def _mean(values: Sequence[float]) -> float:
    return sum(values) / len(values)


def passes_min_volume(
    metric: Metric, window: Sequence[DayRow], settings: DetectionSettings
) -> bool:
    """True when the baseline window has enough volume for ``metric`` to be scored."""
    if not window:
        return False
    match metric:
        case Metric.COST | Metric.CLICKS | Metric.IMPRESSIONS:
            return _mean([r.cost for r in window]) >= settings.min_cost
        case Metric.CTR:
            return _mean([r.impressions for r in window]) >= settings.min_impressions_ctr
        case Metric.CPC:
            return _mean([r.clicks for r in window]) >= settings.min_clicks_cpc
        case Metric.CONVERSIONS:
            return _mean([r.conversions for r in window]) >= settings.min_conversions
        case Metric.CVR | Metric.CPA:
            return (
                _mean([r.clicks for r in window]) >= settings.min_clicks_cvr
                and _mean([r.conversions for r in window]) >= settings.min_conversions
            )
    raise ValueError(f"unknown metric: {metric!r}")  # pragma: no cover

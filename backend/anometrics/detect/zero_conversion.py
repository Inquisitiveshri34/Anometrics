"""Next-morning zero-conversion (tracking failure) rule (detection-method §7)."""

from __future__ import annotations

from collections.abc import Sequence
from collections.abc import Set as AbstractSet
from datetime import date, timedelta

from anometrics.detect.baseline import select_baseline
from anometrics.detect.scoring import centre_and_spread, spread_floor
from anometrics.detect.types import (
    Anomaly,
    CampaignActivity,
    DayRow,
    DetectionSettings,
    Direction,
    Metric,
    Rule,
    Severity,
    SkipReason,
)


def zero_conversion_anomaly(
    series: Sequence[DayRow],
    day: date,
    settings: DetectionSettings,
    activity: CampaignActivity,
    flagged: AbstractSet[tuple[Metric, date]],
) -> Anomaly | None:
    """Return a critical anomaly when conversions are 0 although clicks keep arriving."""
    if not activity.active_on(day):
        return None
    row = next((r for r in series if r.day == day), None)
    if row is None or row.conversions != 0:
        return None

    # Candidates are strictly before this date, so the window holds only days <= day - lag.
    settled = day - timedelta(days=settings.conversion_lag_days - 1)
    window = select_baseline(series, Metric.CONVERSIONS, settled, flagged, settings, activity)
    if isinstance(window, SkipReason):
        return None

    mean_conversions = sum(r.conversions for r in window) / len(window)
    if mean_conversions < settings.zero_conv_min_baseline:
        return None
    mean_clicks = sum(r.clicks for r in window) / len(window)
    if row.clicks < settings.zero_conv_min_click_share * mean_clicks:
        return None

    centre, spread = centre_and_spread([r.conversions for r in window], settings.method)
    effective = max(spread, spread_floor(Metric.CONVERSIONS, centre))
    return Anomaly(
        metric=Metric.CONVERSIONS,
        day=day,
        direction=Direction.DROP,
        rule=Rule.ZERO_CONVERSION,
        method=settings.method,
        observed=0.0,
        baseline=mean_conversions,
        spread=spread,
        spread_effective=effective,
        z_score=(0.0 - centre) / effective,
        ratio=0.0,
        threshold=settings.threshold,
        window_start=window[0].day,
        window_end=window[-1].day,
        baseline_days=len(window),
        severity=Severity.CRITICAL,
    )

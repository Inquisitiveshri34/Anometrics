"""Per-campaign decisions: which dates to score and what to flag, skip or retract."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from collections.abc import Set as AbstractSet
from datetime import date, timedelta

from anometrics.detect.baseline import select_baseline
from anometrics.detect.metrics import value
from anometrics.detect.rules import passes_min_volume
from anometrics.detect.scoring import score_value
from anometrics.detect.severity import severity_for
from anometrics.detect.types import (
    CONVERSION_METRICS,
    VOLUME_METRICS,
    Anomaly,
    CampaignActivity,
    DayRow,
    DetectionSettings,
    Metric,
    Rule,
    ScoreResult,
    SkipReason,
    Targets,
)
from anometrics.detect.zero_conversion import zero_conversion_anomaly

_METRIC_ORDER = {metric: i for i, metric in enumerate(Metric)}


def targets_for(
    run_date: date, settings: DetectionSettings, dirty_dates: Iterable[date] = ()
) -> Targets:
    """Dates to score on a run: yesterday, lagged conversion day, and revised (dirty) days."""
    yesterday = run_date - timedelta(days=1)
    settled = yesterday - timedelta(days=settings.conversion_lag_days)
    found: set[tuple[Metric, date]] = {(m, yesterday) for m in VOLUME_METRICS}
    found |= {(m, settled) for m in CONVERSION_METRICS}
    for d in dirty_dates:
        if d >= run_date:
            continue
        found |= {(m, d) for m in VOLUME_METRICS}
        if d <= settled:
            found |= {(m, d) for m in CONVERSION_METRICS}
    ordered = sorted(found, key=lambda t: (t[1], _METRIC_ORDER[t[0]]))
    return Targets(metric_targets=tuple(ordered), zero_conversion_dates=(yesterday,))


def _still_zero_conversion(
    metric: Metric,
    day: date,
    series: Sequence[DayRow],
    settings: DetectionSettings,
    activity: CampaignActivity,
    flagged: AbstractSet[tuple[Metric, date]],
) -> bool:
    """True when the flag on this conversions day is the zero-conversion rule and still holds.

    The ordinary conversions z-score pass only judges ordinary anomalies: with a wide spread (weekly
    swings, small counts) a true zero can score below the threshold, and that must not undo the
    zero-conversion finding.
    """
    return (
        metric is Metric.CONVERSIONS
        and zero_conversion_anomaly(series, day, settings, activity, flagged) is not None
    )


def score_campaign(
    series: Sequence[DayRow],
    *,
    targets: Targets,
    flagged: AbstractSet[tuple[Metric, date]],
    settings: DetectionSettings,
    activity: CampaignActivity,
) -> ScoreResult:
    result = ScoreResult(anomalies=[], retractions=[], skips=[])
    rows = {row.day: row for row in series}

    for metric, day in targets.metric_targets:
        row = rows.get(day)
        if row is None or not activity.active_on(day):
            result.skips.append((metric, day, SkipReason.INACTIVE))
            continue
        observed = value(row, metric)
        if observed is None:
            result.skips.append((metric, day, SkipReason.UNDEFINED))
            continue
        window = select_baseline(series, metric, day, flagged - {(metric, day)}, settings, activity)
        if isinstance(window, SkipReason):
            result.skips.append((metric, day, window))
            continue
        if not passes_min_volume(metric, window, settings):
            result.skips.append((metric, day, SkipReason.LOW_VOLUME))
            continue
        window_values = [v for r in window if (v := value(r, metric)) is not None]
        score = score_value(observed, window_values, metric, settings.method)
        if score is None:
            result.skips.append((metric, day, SkipReason.UNDEFINED))
            continue
        if abs(score.z) >= settings.threshold:
            result.anomalies.append(
                Anomaly(
                    metric=metric,
                    day=day,
                    direction=score.direction,
                    rule=Rule(settings.method),
                    method=settings.method,
                    observed=score.observed,
                    baseline=score.baseline,
                    spread=score.spread,
                    spread_effective=score.spread_effective,
                    z_score=score.z,
                    ratio=score.ratio,
                    threshold=settings.threshold,
                    window_start=window[0].day,
                    window_end=window[-1].day,
                    baseline_days=len(window),
                    severity=severity_for(metric, score.direction, score.z, score.ratio),
                )
            )
        elif (metric, day) in flagged and not _still_zero_conversion(
            metric, day, series, settings, activity, flagged
        ):
            result.retractions.append((metric, day))

    for day in targets.zero_conversion_dates:
        if any(a.metric is Metric.CONVERSIONS and a.day == day for a in result.anomalies):
            continue
        anomaly = zero_conversion_anomaly(series, day, settings, activity, flagged)
        if anomaly is not None:
            result.anomalies.append(anomaly)
    return result

"""Extra engine tests for PR-09 (mad rule, dirty re-scoring, lagged conversions, info anomalies)."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta

from anometrics.detect.engine import score_campaign, targets_for
from anometrics.detect.types import (
    CampaignActivity,
    DayRow,
    DetectionSettings,
    Direction,
    Method,
    Metric,
    Rule,
    Severity,
)

START = date(2026, 1, 1)
ACTIVE = CampaignActivity(first_active_date=START)
SETTINGS = DetectionSettings()
VARIATION = (1.00, 1.04, 0.97, 1.02, 0.99, 1.03, 0.96)


def _series(days: int = 45) -> list[DayRow]:
    return [
        DayRow(
            day=START + timedelta(days=i),
            impressions=10_000 * VARIATION[i % 7],
            clicks=400 * VARIATION[i % 7],
            cost=3880.0 * VARIATION[i % 7],
            conversions=12.0 * VARIATION[i % 7],
        )
        for i in range(days)
    ]


def _with_day(series: list[DayRow], day: date, **changes: float) -> list[DayRow]:
    return [replace(r, **changes) if r.day == day else r for r in series]


def test_mad_method_produces_mad_rule() -> None:
    day = START + timedelta(days=40)
    series = _with_day(_series(), day, cost=3880.0 * 3.5)
    settings = replace(SETTINGS, method=Method.MAD)
    result = score_campaign(
        series,
        targets=targets_for(day + timedelta(days=1), settings),
        flagged=set(),
        settings=settings,
        activity=ACTIVE,
    )
    cost = next(a for a in result.anomalies if a.metric is Metric.COST)
    assert cost.rule is Rule.MAD
    assert cost.method is Method.MAD


def test_dirty_dates_can_add_and_retract_in_one_run() -> None:
    new_spike, old_spike = START + timedelta(days=35), START + timedelta(days=30)
    series = _with_day(_series(), new_spike, cost=3880.0 * 3.5)
    run = START + timedelta(days=41)
    result = score_campaign(
        series,
        targets=targets_for(run, SETTINGS, dirty_dates=[new_spike, old_spike]),
        flagged={(Metric.COST, old_spike)},
        settings=SETTINGS,
        activity=ACTIVE,
    )
    assert any(a.metric is Metric.COST and a.day == new_spike for a in result.anomalies)
    assert (Metric.COST, old_spike) in result.retractions
    assert (Metric.COST, new_spike) not in result.retractions


def test_lagged_conversion_drop_is_flagged_bad() -> None:
    run = START + timedelta(days=42)
    target = run - timedelta(days=1 + SETTINGS.conversion_lag_days)
    series = _with_day(_series(), target, conversions=12.0 * 0.2)
    result = score_campaign(
        series,
        targets=targets_for(run, SETTINGS),
        flagged=set(),
        settings=SETTINGS,
        activity=ACTIVE,
    )
    conv = next(a for a in result.anomalies if a.metric is Metric.CONVERSIONS and a.day == target)
    assert conv.direction is Direction.DROP
    assert conv.severity in {Severity.WARNING, Severity.CRITICAL}
    assert conv.rule is Rule.ZSCORE


def test_good_direction_spike_is_info() -> None:
    day = START + timedelta(days=40)
    series = _with_day(_series(), day, clicks=400 * 1.5, impressions=10_000 * 0.5 + 1)
    # CTR rises sharply (good), CPC falls (good).
    result = score_campaign(
        series,
        targets=targets_for(day + timedelta(days=1), SETTINGS),
        flagged=set(),
        settings=SETTINGS,
        activity=ACTIVE,
    )
    ctr = next(a for a in result.anomalies if a.metric is Metric.CTR)
    assert ctr.direction is Direction.SPIKE
    assert ctr.severity is Severity.INFO
    cpc = next(a for a in result.anomalies if a.metric is Metric.CPC)
    assert cpc.direction is Direction.DROP and cpc.severity is Severity.INFO


def test_dirty_date_in_the_future_is_ignored() -> None:
    run = date(2026, 2, 1)
    plain = targets_for(run, SETTINGS)
    assert targets_for(run, SETTINGS, dirty_dates=[run, run + timedelta(days=3)]) == plain


def test_targets_are_sorted_and_deduplicated() -> None:
    run = date(2026, 2, 1)
    t = targets_for(run, SETTINGS, dirty_dates=[date(2026, 1, 31), date(2026, 1, 31)])
    assert len(set(t.metric_targets)) == len(t.metric_targets)
    assert list(t.metric_targets) == sorted(
        t.metric_targets, key=lambda x: (x[1], list(Metric).index(x[0]))
    )


def test_severity_with_missing_ratio_uses_z_only() -> None:
    from anometrics.detect.severity import severity_for

    assert severity_for(Metric.COST, Direction.SPIKE, 4.0, None) is Severity.WARNING
    assert severity_for(Metric.COST, Direction.SPIKE, 6.0, None) is Severity.CRITICAL

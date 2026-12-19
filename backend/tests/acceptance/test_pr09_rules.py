"""PR-09 acceptance tests: volume rules, severity, zero-conversion rule, targets, engine."""
from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta

import pytest

from anometrics.detect.engine import score_campaign, targets_for
from anometrics.detect.rules import passes_min_volume
from anometrics.detect.severity import is_bad, severity_for
from anometrics.detect.types import (
    CampaignActivity, DayRow, DetectionSettings, Direction, Metric, Rule, Severity, SkipReason,
)
from anometrics.detect.zero_conversion import zero_conversion_anomaly

START = date(2026, 1, 1)
ACTIVE = CampaignActivity(first_active_date=START)
SETTINGS = DetectionSettings()
VARIATION = (1.00, 1.04, 0.97, 1.02, 0.99, 1.03, 0.96)


def _series(days=45, impressions=10_000, clicks=400, cost=3880.0, conversions=12.0):
    rows = []
    for i in range(days):
        f = VARIATION[i % len(VARIATION)]
        rows.append(DayRow(day=START + timedelta(days=i), impressions=impressions * f,
                           clicks=clicks * f, cost=cost * f, conversions=conversions * f))
    return rows


def _window(n=14, **kw):
    return _series(days=n, **kw)


# --- minimum volume --------------------------------------------------------------------------

@pytest.mark.parametrize(("metric", "kwargs", "expected"), [
    (Metric.CVR, {"clicks": 8, "conversions": 0.4}, False),
    (Metric.CVR, {"clicks": 31, "conversions": 2.1}, True),
    (Metric.CPA, {"clicks": 29, "conversions": 5}, False),
    (Metric.CTR, {"impressions": 480}, False),
    (Metric.CTR, {"impressions": 520}, True),
    (Metric.CPC, {"clicks": 19}, False),
    (Metric.CPC, {"clicks": 21}, True),
    (Metric.CONVERSIONS, {"conversions": 1.9}, False),
    (Metric.CONVERSIONS, {"conversions": 2.1}, True),
    (Metric.COST, {"cost": 0.5}, False),
    (Metric.CLICKS, {"cost": 5.0, "clicks": 2}, True),
])
def test_minimum_volume(metric, kwargs, expected):
    assert passes_min_volume(metric, _window(**kwargs), SETTINGS) is expected


# --- severity --------------------------------------------------------------------------------

@pytest.mark.parametrize(("metric", "direction", "bad"), [
    (Metric.COST, Direction.SPIKE, True), (Metric.COST, Direction.DROP, True),
    (Metric.CLICKS, Direction.SPIKE, True), (Metric.CLICKS, Direction.DROP, True),
    (Metric.IMPRESSIONS, Direction.SPIKE, True), (Metric.IMPRESSIONS, Direction.DROP, True),
    (Metric.CTR, Direction.SPIKE, False), (Metric.CTR, Direction.DROP, True),
    (Metric.CPC, Direction.SPIKE, True), (Metric.CPC, Direction.DROP, False),
    (Metric.CONVERSIONS, Direction.SPIKE, False), (Metric.CONVERSIONS, Direction.DROP, True),
    (Metric.CVR, Direction.SPIKE, False), (Metric.CVR, Direction.DROP, True),
    (Metric.CPA, Direction.SPIKE, True), (Metric.CPA, Direction.DROP, False),
])
def test_bad_direction_table(metric, direction, bad):
    assert is_bad(metric, direction) is bad


@pytest.mark.parametrize(("metric", "direction", "z", "ratio", "expected"), [
    (Metric.COST, Direction.SPIKE, 20.3, 3.2, Severity.CRITICAL),
    (Metric.COST, Direction.SPIKE, 4.0, 3.0, Severity.CRITICAL),   # ratio rule
    (Metric.COST, Direction.SPIKE, 4.0, 1.8, Severity.WARNING),
    (Metric.COST, Direction.DROP, -4.0, 0.2, Severity.CRITICAL),   # ratio rule on drops
    (Metric.COST, Direction.DROP, -4.0, 0.3, Severity.WARNING),
    (Metric.CTR, Direction.DROP, -6.0, 0.5, Severity.CRITICAL),    # z rule
    (Metric.CTR, Direction.DROP, -4.0, 0.1, Severity.WARNING),     # ratio rule does not apply to ctr
    (Metric.CPC, Direction.SPIKE, 4.0, 3.5, Severity.WARNING),     # ratio rule does not apply to cpc
    (Metric.CONVERSIONS, Direction.SPIKE, 8.0, 4.0, Severity.INFO),
    (Metric.CPA, Direction.DROP, -5.0, 0.4, Severity.INFO),
])
def test_severity(metric, direction, z, ratio, expected):
    assert severity_for(metric, direction, z, ratio) is expected


# --- zero-conversion rule --------------------------------------------------------------------

def _with_day(series, day, **changes):
    return [replace(r, **changes) if r.day == day else r for r in series]


def test_zero_conversion_fires_with_normal_clicks():
    day = START + timedelta(days=40)
    series = _with_day(_series(), day, conversions=0.0, clicks=380.0)
    anomaly = zero_conversion_anomaly(series, day, SETTINGS, ACTIVE, set())
    assert anomaly is not None
    assert anomaly.rule is Rule.ZERO_CONVERSION and anomaly.severity is Severity.CRITICAL
    assert anomaly.metric is Metric.CONVERSIONS and anomaly.direction is Direction.DROP
    assert anomaly.observed == 0.0 and anomaly.ratio == 0.0
    assert anomaly.baseline == pytest.approx(12.0, rel=0.05)
    assert anomaly.window_end <= day - timedelta(days=SETTINGS.conversion_lag_days)
    assert anomaly.baseline_days == 14


def test_zero_conversion_not_when_clicks_also_stop():
    day = START + timedelta(days=40)
    series = _with_day(_series(), day, conversions=0.0, clicks=0.0, cost=0.0, impressions=0.0)
    assert zero_conversion_anomaly(series, day, SETTINGS, ACTIVE, set()) is None


def test_zero_conversion_not_when_clicks_far_below_normal():
    day = START + timedelta(days=40)
    series = _with_day(_series(), day, conversions=0.0, clicks=150.0)
    assert zero_conversion_anomaly(series, day, SETTINGS, ACTIVE, set()) is None


def test_zero_conversion_not_for_low_baseline():
    day = START + timedelta(days=40)
    series = _with_day(_series(conversions=0.4), day, conversions=0.0)
    assert zero_conversion_anomaly(series, day, SETTINGS, ACTIVE, set()) is None


# --- targets ---------------------------------------------------------------------------------

def test_targets_for_a_normal_run():
    run = date(2026, 2, 1)
    t = targets_for(run, SETTINGS)
    volume = {(m, date(2026, 1, 31)) for m in (Metric.COST, Metric.CLICKS, Metric.IMPRESSIONS, Metric.CTR, Metric.CPC)}
    conversion = {(m, date(2026, 1, 29)) for m in (Metric.CONVERSIONS, Metric.CVR, Metric.CPA)}
    assert set(t.metric_targets) == volume | conversion
    assert t.zero_conversion_dates == (date(2026, 1, 31),)


def test_targets_for_dirty_dates_respect_conversion_lag():
    run = date(2026, 2, 1)
    t = set(targets_for(run, SETTINGS, dirty_dates=[date(2026, 1, 30), date(2026, 1, 28)]).metric_targets)
    assert (Metric.COST, date(2026, 1, 30)) in t
    assert (Metric.CONVERSIONS, date(2026, 1, 30)) not in t     # too fresh for conversion metrics
    assert (Metric.CONVERSIONS, date(2026, 1, 28)) in t
    assert (Metric.CPA, date(2026, 1, 28)) in t


# --- engine ----------------------------------------------------------------------------------

def test_score_campaign_finds_spend_spike_with_all_fields():
    spike_day = START + timedelta(days=40)
    series = _with_day(_series(), spike_day, cost=3880.0 * 3.5)
    result = score_campaign(series, targets=targets_for(spike_day + timedelta(days=1), SETTINGS),
                            flagged=set(), settings=SETTINGS, activity=ACTIVE)
    cost = next(a for a in result.anomalies if a.metric is Metric.COST)
    assert cost.day == spike_day and cost.direction is Direction.SPIKE
    assert cost.severity is Severity.CRITICAL and cost.rule is Rule.ZSCORE
    assert cost.baseline_days == 14 and cost.threshold == 3.0
    assert cost.window_end == spike_day - timedelta(days=1)
    assert cost.window_start == spike_day - timedelta(days=14)
    assert cost.ratio == pytest.approx(3.5, rel=0.1)
    assert any(a.metric is Metric.CPC for a in result.anomalies)     # cost per click rose too
    assert not any(a.metric is Metric.CLICKS for a in result.anomalies)


def test_score_campaign_reports_skips():
    day = START + timedelta(days=40)
    small = _series(clicks=8, conversions=0.4, impressions=300, cost=40)
    result = score_campaign(small, targets=targets_for(day + timedelta(days=3), SETTINGS),
                            flagged=set(), settings=SETTINGS, activity=ACTIVE)
    reasons = {(m, r) for (m, _d, r) in result.skips}
    assert (Metric.CVR, SkipReason.LOW_VOLUME) in reasons
    assert (Metric.CTR, SkipReason.LOW_VOLUME) in reasons
    assert not result.anomalies


def test_score_campaign_skips_inactive_and_undefined():
    day = START + timedelta(days=40)
    series = _with_day(_series(), day, clicks=0.0)
    result = score_campaign(series, targets=targets_for(day + timedelta(days=1), SETTINGS),
                            flagged=set(), settings=SETTINGS, activity=ACTIVE)
    assert (Metric.CPC, day, SkipReason.UNDEFINED) in result.skips
    paused = CampaignActivity(first_active_date=START, inactive_from=day)
    result = score_campaign(_series(), targets=targets_for(day + timedelta(days=1), SETTINGS),
                            flagged=set(), settings=SETTINGS, activity=paused)
    assert (Metric.COST, day, SkipReason.INACTIVE) in result.skips


def test_score_campaign_retracts_previous_anomaly_after_revision():
    day = START + timedelta(days=40)
    result = score_campaign(_series(), targets=targets_for(day + timedelta(days=1), SETTINGS),
                            flagged={(Metric.COST, day)}, settings=SETTINGS, activity=ACTIVE)
    assert (Metric.COST, day) in result.retractions
    assert not any(a.metric is Metric.COST and a.day == day for a in result.anomalies)


def test_score_campaign_adds_zero_conversion_next_morning():
    day = START + timedelta(days=40)
    series = _with_day(_series(), day, conversions=0.0, clicks=390.0)
    result = score_campaign(series, targets=targets_for(day + timedelta(days=1), SETTINGS),
                            flagged=set(), settings=SETTINGS, activity=ACTIVE)
    zero = [a for a in result.anomalies if a.rule is Rule.ZERO_CONVERSION]
    assert len(zero) == 1 and zero[0].day == day

"""PR-08 acceptance tests: pure metric values, baseline selection and scoring."""
from __future__ import annotations

import statistics
from dataclasses import replace
from datetime import date, timedelta

import pytest
from hypothesis import given, settings as hyp_settings
from hypothesis import strategies as st

from anometrics.detect.baseline import select_baseline
from anometrics.detect.metrics import value
from anometrics.detect.scoring import centre_and_spread, score_value, spread_floor
from anometrics.detect.types import (
    CampaignActivity, DayRow, DetectionSettings, Direction, Method, Metric, SkipReason,
)

START = date(2026, 1, 1)
ACTIVE = CampaignActivity(first_active_date=START)
SETTINGS = DetectionSettings()


def _series(costs, start=START):
    return [DayRow(day=start + timedelta(days=i), impressions=10_000, clicks=400, cost=c, conversions=12)
            for i, c in enumerate(costs)]


def _days(window):
    return [row.day for row in window]


# --- metric values ---------------------------------------------------------------------------

def test_ratio_values_are_computed_from_counts():
    row = DayRow(day=START, impressions=1000, clicks=40, cost=400, conversions=4)
    assert value(row, Metric.COST) == 400
    assert value(row, Metric.CTR) == pytest.approx(0.04)
    assert value(row, Metric.CPC) == pytest.approx(10.0)
    assert value(row, Metric.CVR) == pytest.approx(0.1)
    assert value(row, Metric.CPA) == pytest.approx(100.0)


def test_ratio_values_are_undefined_on_zero_denominators():
    row = DayRow(day=START, impressions=0, clicks=0, cost=0, conversions=0)
    for metric in (Metric.CTR, Metric.CPC, Metric.CVR, Metric.CPA):
        assert value(row, metric) is None
    assert value(row, Metric.COST) == 0


# --- baseline selection ----------------------------------------------------------------------

def test_window_is_last_w_days_in_chronological_order():
    series = _series([1000.0] * 30)
    target = START + timedelta(days=25)
    window = select_baseline(series, Metric.COST, target, set(), SETTINGS, ACTIVE)
    assert _days(window) == [target - timedelta(days=k) for k in range(14, 0, -1)]


def test_flagged_days_are_skipped_and_window_extends_back():
    series = _series([1000.0] * 30)
    target = START + timedelta(days=25)
    flagged = {(Metric.COST, target - timedelta(days=2)), (Metric.COST, target - timedelta(days=5))}
    window = select_baseline(series, Metric.COST, target, flagged, SETTINGS, ACTIVE)
    assert len(window) == 14
    assert target - timedelta(days=2) not in _days(window)
    assert target - timedelta(days=5) not in _days(window)
    assert window[0].day == target - timedelta(days=16)


def test_at_most_three_flagged_days_are_excluded():
    series = _series([1000.0] * 30)
    target = START + timedelta(days=25)
    flagged = {(Metric.COST, target - timedelta(days=k)) for k in range(1, 5)}
    days = _days(select_baseline(series, Metric.COST, target, flagged, SETTINGS, ACTIVE))
    for k in (1, 2, 3):
        assert target - timedelta(days=k) not in days
    assert target - timedelta(days=4) in days


def test_flags_on_other_metrics_do_not_matter():
    series = _series([1000.0] * 30)
    target = START + timedelta(days=25)
    window = select_baseline(series, Metric.COST, target, {(Metric.CLICKS, target - timedelta(days=1))},
                             SETTINGS, ACTIVE)
    assert target - timedelta(days=1) in _days(window)


def test_insufficient_history():
    series = _series([1000.0] * 6)
    target = START + timedelta(days=6)
    assert select_baseline(series, Metric.COST, target, set(), SETTINGS, ACTIVE) is SkipReason.INSUFFICIENT_HISTORY


def test_lookback_is_limited_to_two_windows():
    series = _series([1000.0] * 12)                        # 2026-01-01 .. 2026-01-12
    target = START + timedelta(days=12 + 30)               # 30 days after the last row
    assert select_baseline(series, Metric.COST, target, set(), SETTINGS, ACTIVE) is SkipReason.INSUFFICIENT_HISTORY


def test_days_before_first_activity_are_excluded():
    series = _series([1000.0] * 30)
    target = START + timedelta(days=25)
    activity = CampaignActivity(first_active_date=target - timedelta(days=10))
    window = select_baseline(series, Metric.COST, target, set(), SETTINGS, activity)
    assert len(window) == 10 and window[0].day == target - timedelta(days=10)


def test_inactive_days_are_excluded():
    series = _series([1000.0] * 30)
    target = START + timedelta(days=25)
    activity = CampaignActivity(first_active_date=START, inactive_from=target - timedelta(days=3))
    window = select_baseline(series, Metric.COST, target, set(), SETTINGS, activity)
    assert window[-1].day == target - timedelta(days=4)
    assert len(window) == 14


def test_days_with_undefined_ratio_are_excluded():
    series = _series([1000.0] * 30)
    target = START + timedelta(days=25)
    series[24] = replace(series[24], impressions=0, clicks=0)   # target - 1
    window = select_baseline(series, Metric.CTR, target, set(), SETTINGS, ACTIVE)
    assert target - timedelta(days=1) not in _days(window)


def test_filled_zero_days_are_used():
    series = _series([1000.0] * 30)
    target = START + timedelta(days=25)
    series[24] = replace(series[24], impressions=0, clicks=0, cost=0, conversions=0, is_filled=True)
    window = select_baseline(series, Metric.COST, target, set(), SETTINGS, ACTIVE)
    assert target - timedelta(days=1) in _days(window)


# --- scoring ---------------------------------------------------------------------------------

def test_worked_example_1_spend_spike():
    window = [3500, 4300, 3900, 3300, 4400, 3700, 3600, 4100, 4500, 3400, 3800, 4200, 3720, 3900]
    result = score_value(12_400, window, Metric.COST, Method.ZSCORE)
    mean, sd = statistics.mean(window), statistics.stdev(window)
    assert result.baseline == pytest.approx(mean)
    assert result.spread == pytest.approx(sd)
    assert result.spread_effective == pytest.approx(sd)           # floor does not bind
    assert result.z == pytest.approx((12_400 - mean) / sd)
    assert result.z > 6
    assert result.ratio == pytest.approx(12_400 / mean)
    assert result.direction is Direction.SPIKE


EXAMPLE_2 = [3700, 3900, 3800, 4100, 3600, 3950, 3850, 4000, 3750, 3900, 11800, 3800, 4050, 3700]


def test_worked_example_2_mean_method_misses_contaminated_spike():
    result = score_value(9000, EXAMPLE_2, Metric.COST, Method.ZSCORE)
    assert result.baseline == pytest.approx(4421.43, abs=0.01)
    assert result.spread == pytest.approx(2128.44, abs=0.01)
    assert result.z == pytest.approx(2.15, abs=0.01)
    assert abs(result.z) < 3


def test_worked_example_2_mad_method_catches_it_with_floor():
    result = score_value(9000, EXAMPLE_2, Metric.COST, Method.MAD)
    assert result.baseline == pytest.approx(3875.0)
    assert result.spread == pytest.approx(1.4826 * 125)
    assert result.spread_effective == pytest.approx(0.05 * 3875)   # floor binds
    assert result.z == pytest.approx((9000 - 3875) / (0.05 * 3875))
    assert result.ratio == pytest.approx(9000 / 3875)


def test_flat_series_uses_floor():
    result = score_value(1100, [1000.0] * 14, Metric.COST, Method.ZSCORE)
    assert result.spread == 0
    assert result.spread_effective == pytest.approx(50.0)
    assert result.z == pytest.approx(2.0)


def test_ratio_is_none_when_baseline_is_zero():
    result = score_value(5, [0.0] * 14, Metric.CLICKS, Method.ZSCORE)
    assert result.ratio is None
    assert result.spread_effective == pytest.approx(1.0)
    assert result.z == pytest.approx(5.0)


def test_drop_direction():
    assert score_value(100, [1000.0] * 14, Metric.COST, Method.ZSCORE).direction is Direction.DROP


def test_centre_and_spread_mad():
    centre, spread = centre_and_spread([1, 2, 3, 4, 100], Method.MAD)
    assert centre == 3 and spread == pytest.approx(1.4826)


def test_spread_floor_uses_absolute_minimum():
    assert spread_floor(Metric.IMPRESSIONS, 100) == pytest.approx(10.0)
    assert spread_floor(Metric.COST, 10_000) == pytest.approx(500.0)


# --- properties ------------------------------------------------------------------------------

@hyp_settings(max_examples=60, deadline=None)
@given(st.lists(st.floats(min_value=100, max_value=10_000, allow_nan=False), min_size=30, max_size=30),
       st.floats(min_value=0, max_value=50_000, allow_nan=False))
def test_property_no_look_ahead(costs, future_cost):
    series = _series(costs)
    target = START + timedelta(days=24)
    changed = [row if row.day <= target else replace(row, cost=future_cost) for row in series]
    assert select_baseline(series, Metric.COST, target, set(), SETTINGS, ACTIVE) == \
        select_baseline(changed, Metric.COST, target, set(), SETTINGS, ACTIVE)


@hyp_settings(max_examples=60, deadline=None)
@given(st.lists(st.floats(min_value=100, max_value=10_000, allow_nan=False), min_size=14, max_size=14),
       st.floats(min_value=0, max_value=50_000, allow_nan=False))
def test_property_scoring_is_deterministic(window, observed):
    assert score_value(observed, window, Metric.COST, Method.MAD) == \
        score_value(observed, window, Metric.COST, Method.MAD)


@hyp_settings(max_examples=60, deadline=None)
@given(st.lists(st.floats(min_value=100, max_value=10_000, allow_nan=False), min_size=14, max_size=14),
       st.floats(min_value=0, max_value=20_000, allow_nan=False),
       st.floats(min_value=0, max_value=20_000, allow_nan=False))
def test_property_further_from_baseline_never_lowers_abs_z(window, a, b):
    base = score_value(a, window, Metric.COST, Method.ZSCORE).baseline
    near, far = sorted((a, b), key=lambda x: abs(x - base))
    assert abs(score_value(far, window, Metric.COST, Method.ZSCORE).z) >= \
        abs(score_value(near, window, Metric.COST, Method.ZSCORE).z) - 1e-9

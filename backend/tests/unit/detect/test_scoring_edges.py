"""Edge cases for scoring and metric values."""

from __future__ import annotations

import math
from datetime import date

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st

from anometrics.detect import DayRow, Method, Metric, score_value, value
from anometrics.detect.scoring import centre_and_spread


def test_single_value_has_zero_spread() -> None:
    assert centre_and_spread([5.0], Method.ZSCORE) == (5.0, 0.0)


def test_zero_effective_spread_is_not_scored() -> None:
    for method in (Method.ZSCORE, Method.MAD):
        for metric in (Metric.CPC, Metric.CPA):
            assert score_value(0.0, [0.0] * 10, metric, method) is None
            assert score_value(3.0, [0.0] * 10, metric, method) is None


def test_cost_with_zero_baseline_is_still_scored_via_absolute_floor() -> None:
    result = score_value(50.0, [0.0] * 10, Metric.COST, Method.ZSCORE)
    assert result is not None
    assert result.spread_effective == 1.0
    assert result.z == 50.0


def test_unscorable_inputs_return_none() -> None:
    assert score_value(1.0, [], Metric.COST, Method.ZSCORE) is None
    assert score_value(math.nan, [1.0] * 10, Metric.COST, Method.ZSCORE) is None
    assert score_value(math.inf, [1.0] * 10, Metric.COST, Method.ZSCORE) is None
    assert score_value(1.0, [1.0, math.nan] * 5, Metric.COST, Method.MAD) is None
    # overflow in the division must not leak inf
    assert score_value(1e308, [-1e308] * 10, Metric.COST, Method.ZSCORE) is None


@settings(max_examples=100, deadline=None)
@example(
    2.2797743486298733e58, [1.2681665766079035e-250], Metric.COST, Method.ZSCORE
)  # ratio overflowed to inf
@given(
    st.floats(allow_nan=True, allow_infinity=True),
    st.lists(st.floats(allow_nan=True, allow_infinity=True), max_size=20),
    st.sampled_from(list(Metric)),
    st.sampled_from(list(Method)),
)
def test_score_never_contains_inf_or_nan(
    observed: float, window: list[float], metric: Metric, method: Method
) -> None:
    result = score_value(observed, window, metric, method)
    if result is not None:
        for number in (
            result.observed,
            result.baseline,
            result.spread,
            result.spread_effective,
            result.z,
        ):
            assert math.isfinite(number)
        assert result.ratio is None or math.isfinite(result.ratio)


def test_remaining_metrics() -> None:
    row = DayRow(day=date(2026, 1, 1), impressions=200, clicks=10, cost=5.0, conversions=2.5)
    assert value(row, Metric.CLICKS) == 10
    assert value(row, Metric.IMPRESSIONS) == 200
    assert value(row, Metric.CONVERSIONS) == pytest.approx(2.5)


def test_overflowing_ratio_is_missing_not_inf() -> None:
    result = score_value(
        2.2797743486298733e58, [1.2681665766079035e-250], Metric.COST, Method.ZSCORE
    )
    assert result is not None
    assert result.ratio is None
    assert math.isfinite(result.z)

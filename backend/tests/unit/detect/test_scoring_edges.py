"""Edge cases for scoring and metric values."""

from __future__ import annotations

import math
from datetime import date

import pytest

from anometrics.detect import DayRow, Method, Metric, score_value, value
from anometrics.detect.scoring import centre_and_spread


def test_single_value_has_zero_spread() -> None:
    assert centre_and_spread([5.0], Method.ZSCORE) == (5.0, 0.0)


def test_zero_baseline_and_zero_floor_gives_infinite_or_zero_z() -> None:
    assert score_value(0.0, [0.0] * 10, Metric.CPC, Method.ZSCORE).z == 0.0
    assert score_value(3.0, [0.0] * 10, Metric.CPC, Method.ZSCORE).z == math.inf


def test_remaining_metrics() -> None:
    row = DayRow(day=date(2026, 1, 1), impressions=200, clicks=10, cost=5.0, conversions=2.5)
    assert value(row, Metric.CLICKS) == 10
    assert value(row, Metric.IMPRESSIONS) == 200
    assert value(row, Metric.CONVERSIONS) == pytest.approx(2.5)

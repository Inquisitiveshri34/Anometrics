"""Extra baseline-selection tests: window sizes, min history, duplicate days."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from anometrics.detect import (
    CampaignActivity,
    DayRow,
    DetectionSettings,
    Metric,
    SkipReason,
    select_baseline,
)

START = date(2026, 1, 1)
ACTIVE = CampaignActivity(first_active_date=START)


def _series(n: int) -> list[DayRow]:
    return [
        DayRow(
            day=START + timedelta(days=i), impressions=1000, clicks=50, cost=100.0, conversions=3
        )
        for i in range(n)
    ]


@pytest.mark.parametrize("window", [7, 28])
def test_window_size_is_respected(window: int) -> None:
    settings = DetectionSettings(window_days=window)
    target = START + timedelta(days=80)
    result = select_baseline(_series(100), Metric.COST, target, set(), settings, ACTIVE)
    assert not isinstance(result, SkipReason)
    assert len(result) == window
    assert result[-1].day == target - timedelta(days=1)
    assert result[0].day == target - timedelta(days=window)


def test_lookback_limit_scales_with_window() -> None:
    settings = DetectionSettings(window_days=7)
    # rows 0..9 only; target is 20 days after the last row -> outside 2*7 days
    target = START + timedelta(days=10 + 20)
    result = select_baseline(_series(10), Metric.COST, target, set(), settings, ACTIVE)
    assert result is SkipReason.INSUFFICIENT_HISTORY


def test_min_history_days_five_accepts_five_rows() -> None:
    settings = DetectionSettings(min_history_days=5)
    target = START + timedelta(days=5)
    result = select_baseline(_series(5), Metric.COST, target, set(), settings, ACTIVE)
    assert not isinstance(result, SkipReason)
    assert len(result) == 5


def test_min_history_days_five_rejects_four_rows() -> None:
    settings = DetectionSettings(min_history_days=5)
    target = START + timedelta(days=4)
    result = select_baseline(_series(4), Metric.COST, target, set(), settings, ACTIVE)
    assert result is SkipReason.INSUFFICIENT_HISTORY


def test_duplicate_days_are_rejected() -> None:
    series = _series(20)
    series.append(series[3])
    with pytest.raises(ValueError, match="duplicate"):
        select_baseline(
            series, Metric.COST, START + timedelta(days=20), set(), DetectionSettings(), ACTIVE
        )


def test_unsorted_series_gives_chronological_window() -> None:
    series = list(reversed(_series(20)))
    target = START + timedelta(days=20)
    result = select_baseline(series, Metric.COST, target, set(), DetectionSettings(), ACTIVE)
    assert not isinstance(result, SkipReason)
    assert [r.day for r in result] == sorted(r.day for r in result)


def test_never_active_campaign_has_no_history() -> None:
    result = select_baseline(
        _series(20),
        Metric.COST,
        START + timedelta(days=20),
        set(),
        DetectionSettings(),
        CampaignActivity(first_active_date=None),
    )
    assert result is SkipReason.INSUFFICIENT_HISTORY

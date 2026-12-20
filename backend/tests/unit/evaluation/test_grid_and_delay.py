"""Grid sizes and the delay rule (PR-25 additional tests)."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from anometrics.evaluation.grid import DEFAULTS, build_grid
from anometrics.evaluation.matching import match
from anometrics.evaluation.metrics import summarise
from anometrics.evaluation.types import Detection, Label

D = date(2026, 1, 25)


def test_default_grid_has_36_distinct_points():
    points = build_grid("default")
    assert len(points) == 36
    assert len(set(points)) == 36
    assert {p.method for p in points} == {"zscore", "mad"}
    assert {p.window_days for p in points} == {7, 14, 28}
    assert {p.threshold for p in points} == {2.5, 3.0, 3.5}
    assert {p.zero_conv_min_baseline for p in points} == {3, 5}


def test_quick_grid_is_the_documented_defaults():
    assert build_grid("quick") == [DEFAULTS]
    assert (DEFAULTS.method, DEFAULTS.window_days, DEFAULTS.threshold) == ("zscore", 14, 3.5)
    assert DEFAULTS.zero_conv_min_baseline == 3


def test_unknown_grid_is_rejected():
    with pytest.raises(ValueError):
        build_grid("huge")


def test_delay_counts_run_date_not_metric_date():
    label = Label("A1", "ACC1", "C1", "cost", "budget_spike", D, D, "critical")
    # The metric day is D, but the alert was only raised 4 days later (late data).
    late = Detection("ACC1", "C1", "cost", "zscore", D, D + timedelta(days=4), "critical")
    metrics = summarise(match([late], [label]), [label], campaign_months=1.0)
    assert metrics.median_delay_days == 4.0


def test_delay_uses_earliest_run_date_of_the_matches():
    labels = [Label("A1", "ACC1", "C1", m, "budget_spike", D, D, None) for m in ("cost", "clicks")]
    detections = [
        Detection("ACC1", "C1", "cost", "zscore", D, D + timedelta(days=3), "warning"),
        Detection("ACC1", "C1", "clicks", "zscore", D, D + timedelta(days=1), "warning"),
    ]
    metrics = summarise(match(detections, labels), labels, campaign_months=1.0)
    assert metrics.median_delay_days == 1.0


def test_no_alerts_gives_none_not_a_crash():
    label = Label("A1", "ACC1", "C1", "cost", "budget_spike", D, D, "critical")
    metrics = summarise(match([], [label]), [label], campaign_months=1.0)
    assert metrics.precision is None and metrics.f1 is None
    assert metrics.recall_all == 0.0 and metrics.false_alarms_per_campaign_month == 0.0


def test_variants_grid_is_c_at_two_thresholds():
    low, high = build_grid("variants")
    assert (low.threshold, high.threshold) == (3.0, 3.5)
    assert {low.method, high.method} == {"zscore"}

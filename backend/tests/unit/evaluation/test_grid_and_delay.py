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
    assert (DEFAULTS.method, DEFAULTS.window_days, DEFAULTS.threshold) == ("zscore", 14, 3.0)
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


def test_variants_grid_is_a_b_c():
    a, b, c = build_grid("variants")
    assert (a.threshold, b.threshold, c.threshold) == (3.0, 3.5, 3.5)
    assert (a.evidence_only_ratio, b.evidence_only_ratio, c.evidence_only_ratio) == (
        False,
        False,
        True,
    )


def test_ratio_metrics_are_evidence_only_when_anchored():
    from anometrics.evaluation.matching import keep_ratio_as_evidence_only

    other = D + timedelta(days=1)
    detections = [
        Detection("ACC1", "C1", "cpa", "zscore", D, D, "critical"),  # alone: dropped
        Detection("ACC1", "C1", "cvr", "zscore", other, other, "critical"),  # anchored below
        Detection("ACC1", "C1", "conversions", "zscore", other, other, "warning"),
        Detection("ACC1", "C2", "cost", "zscore", D, D, "warning"),  # other campaign, no effect
    ]
    kept = keep_ratio_as_evidence_only(detections)
    assert [(d.metric, d.metric_date) for d in kept] == [
        ("cvr", other),
        ("conversions", other),
        ("cost", D),
    ]

"""PR-25 acceptance tests: matching rules, metrics, evaluate command outputs and isolation."""
from __future__ import annotations

import csv
from datetime import date, timedelta

import pytest

from anometrics.evaluation.matching import match
from anometrics.evaluation.metrics import summarise
from anometrics.evaluation.types import Detection, Label
from tests.helpers.mini import prepare_mini, quick_seed

D = date(2026, 1, 25)


def label(aid, metric, typ="budget_spike", start=D, end=D, severity="critical", campaign="C1"):
    return Label(aid, "ACC1", campaign, metric, typ, start, end, severity)


def det(metric, day=D, rule="zscore", run=None, severity="critical", campaign="C1"):
    return Detection("ACC1", campaign, metric, rule, day, run or day + timedelta(days=1), severity)


def test_matching_window_metric_and_zero_out_rule():
    labels = [label("A1", "cost"), label("A2", "conversions", typ="zero_out", start=D, end=D + timedelta(days=1),
                                         campaign="C2")]
    detections = [
        det("cost", D + timedelta(days=1)),                                     # end + 1 day: matches
        det("cost", D + timedelta(days=2)),                                     # too late: unmatched
        det("conversions", D, rule="zero_conversion", campaign="C2"),           # zero_out via rule
        det("clicks", D, campaign="C9"),                                        # other campaign
    ]
    result = match(detections, labels)
    assert set(result.matched) == {"A1", "A2"}
    assert {(d.campaign, d.metric_date) for d in result.unmatched} == {("C1", D + timedelta(days=2)),
                                                                       ("C9", D)}


def test_level_shift_counts_only_its_first_two_days():
    labels = [label("S1", "cost", typ="level_shift", start=D, end=D + timedelta(days=20))]
    result = match([det("cost", D + timedelta(days=2)), det("cost", D + timedelta(days=3))], labels)
    assert len(result.matched["S1"]) == 1
    assert [d.metric_date for d in result.unmatched] == [D + timedelta(days=3)]


def test_metrics_from_a_hand_built_case():
    labels = [
        label("A1", "cost"), label("A1", "clicks"),                     # one anomaly, two expected metrics
        label("A2", "cpc", start=D + timedelta(days=5), end=D + timedelta(days=5), severity="warning"),
        label("A3", "cost", start=D + timedelta(days=9), end=D + timedelta(days=9), campaign="C3"),
    ]
    detections = [
        det("cost", D, run=D + timedelta(days=1)),                      # A1 (delay 1)
        det("clicks", D, run=D + timedelta(days=1), severity="warning"),  # A1, same alert
        det("cpc", D + timedelta(days=5), run=D + timedelta(days=6), severity="critical"),  # A2, severity disagrees
        det("cost", D + timedelta(days=15), campaign="C4"),             # false alarm
    ]
    metrics = summarise(match(detections, labels), labels, campaign_months=2.0, user_false_positives=3)
    assert metrics.precision == pytest.approx(2 / 3)                    # alerts: (C1,D) TP, (C1,D+5) TP, (C4,D+15) FP
    assert metrics.recall_all == pytest.approx(2 / 3)                   # A1, A2 of A1-A3
    assert metrics.recall_major == pytest.approx(1 / 2)                 # critical: A1, A3
    assert metrics.f1 == pytest.approx(2 / 3)
    assert metrics.median_delay_days == pytest.approx(1.0)
    assert metrics.false_alarms_per_campaign_month == pytest.approx(0.5)
    assert metrics.severity_agreement == pytest.approx(1 / 2)           # A1 agrees, A2 does not
    assert metrics.user_false_positives == 3


@pytest.mark.integration
def test_evaluate_quick_grid_on_mini(tmp_path, cli, sql):
    quick_seed(cli, tmp_path / "main")
    two = sql("SELECT id FROM alerts ORDER BY metric_date LIMIT 2")
    for row in two:
        sql("UPDATE alerts SET status = 'false_positive' WHERE id = :a", a=row["id"])
    before = sql("SELECT (SELECT count(*) FROM anomalies) AS a, (SELECT count(*) FROM alerts) AS b, "
                 "(SELECT count(*) FROM daily_metrics) AS m")[0]

    manifest = prepare_mini(tmp_path / "eval")
    out = tmp_path / "out"
    cli("evaluate", "--manifest", manifest, "--grid", "quick", "--out", out)
    with (out / "results.csv").open(newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 1
    expected_columns = ["dataset_id", "checksum", "commit", "method", "window_days", "threshold",
                        "zero_conv_min_baseline", "precision", "recall_all", "recall_major", "f1",
                        "median_delay_days", "false_alarms_per_campaign_month", "severity_agreement",
                        "user_false_positives"]
    assert list(rows[0]) == expected_columns
    row = rows[0]
    assert row["dataset_id"] == "synthetic_mini" and len(row["checksum"]) == 64 and row["commit"]
    assert (row["method"], row["window_days"], float(row["threshold"])) == ("zscore", "14", 3.5)
    assert float(row["recall_major"]) == 1.0
    assert float(row["median_delay_days"]) <= 1.0
    assert "User-marked false positives: 2" in (out / "results.md").read_text()

    after = sql("SELECT (SELECT count(*) FROM anomalies) AS a, (SELECT count(*) FROM alerts) AS b, "
                "(SELECT count(*) FROM daily_metrics) AS m")[0]
    assert after == before, "evaluation must not touch the main tables"


@pytest.mark.integration
def test_evaluate_is_reproducible(tmp_path, cli):
    manifest = prepare_mini(tmp_path / "eval")
    cli("evaluate", "--manifest", manifest, "--grid", "quick", "--out", tmp_path / "a")
    cli("evaluate", "--manifest", manifest, "--grid", "quick", "--out", tmp_path / "b")
    assert (tmp_path / "a" / "results.csv").read_text() == (tmp_path / "b" / "results.csv").read_text()

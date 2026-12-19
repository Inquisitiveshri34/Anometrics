# PR-25 — Evaluation command and report

| Field | Value |
| --- | --- |
| Milestone | M8 Evaluation and release |
| Branch | `eval/grid-and-report` |
| Backlog | AN-100, AN-101, AN-102, AN-107 |
| Stories / requirements | US-29; FR-26; PRD §8; AC-17.3 |
| Depends on | PR-10, PR-07 (best after PR-20) |
| Size | L |

## 1. Goal

Measure detection quality on labelled datasets — precision, recall, delay, false alarms, severity agreement — for a grid of settings, reproducibly, without touching the main tables; then choose default settings from the evidence and write the evaluation report honestly.

## 2. Context

Read `docs/data/dataset-manifest-spec.md` §7 (labels and matching) and `docs/detection/detection-method.md` §11.

## 3. Files

**Add**

| File | Responsibility |
| --- | --- |
| `backend/anometrics/evaluation/__init__.py` | — |
| `backend/anometrics/evaluation/types.py` | `Label`, `Detection`, `MatchResult`, `Metrics` — **§4** |
| `backend/anometrics/evaluation/matching.py` | `match(detections, labels) -> MatchResult` — **§4** |
| `backend/anometrics/evaluation/metrics.py` | `summarise(result, labels, *, campaign_months, user_false_positives=0) -> Metrics` — **§4** |
| `backend/anometrics/evaluation/grid.py` | `quick` = defaults only; `default` = method {zscore, mad} × window {7, 14, 28} × threshold {2.5, 3.0, 3.5} × zero_conv_min_baseline {3, 5} |
| `backend/anometrics/evaluation/replay.py` | For each grid point: in an **isolated temporary schema or database** (dropped afterwards), replay the dataset day by day (pipeline with `--as-of`) using that point's settings; collect detections |
| `backend/anometrics/evaluation/report.py` | Write `results.csv` and `results.md` into `--out` (default `docs/evaluation/results/<dataset_id>/`) and append an entry to `docs/evaluation/experiment-log.md` |
| `data/manifests/synthetic_seasonal_v1.yaml`, `synthetic_small_v1.yaml`, `synthetic_shift_v1.yaml` | Stress datasets (data-sources §3.3) + generated labels in `data/labels/` |
| `docs/evaluation/experiment-log.md`, `docs/evaluation/evaluation-report.md` | Log and final report: datasets (ID + checksum), method, results tables, chosen defaults, limitations (risk R14), readability review result (AN-107) |
| `backend/tests/acceptance/test_pr25_evaluation.py` | **Locked, §5.1** |
| `scripts/verify/pr-25.sh` | **Exact, §6** |

**Modify**

| File | Change |
| --- | --- |
| `backend/anometrics/cli.py` | `evaluate --manifest PATH [--grid default|quick] [--out DIR]` |
| `Makefile` | `eval` → evaluate every evaluation manifest with `--grid default` |
| `docs/planning/decision-log.md` | New entries for chosen defaults (supersede parts of D1/D2/D15 if evidence says so) and the same-weekday baseline question |
| `docs/detection/detection-method.md` | §11 with measured numbers |
| `docs/requirements/PRD.md` | §8 targets marked met / not met with links |
| Defaults migration (only if defaults change) | `20270310_0007_detection_defaults.py` |
| `CHANGELOG.md` | Unreleased: "Evaluation command, stress datasets and evaluation report" |

**`results.csv` columns (in this order):** `dataset_id, checksum, commit, method, window_days, threshold, zero_conv_min_baseline, precision, recall_all, recall_major, f1, median_delay_days, false_alarms_per_campaign_month, severity_agreement, user_false_positives`.

**`results.md`** contains a Markdown table of the same rows and the line `User-marked false positives: N` (count of alerts with status `false_positive` in the **main** database).

**Per-metric breakdown (needed for decision OD6):** `evaluation-report.md` must also report precision (and severity agreement) **broken down by metric** — at least `cpa` and `cvr` against the other metrics — so [OD6](../planning/decision-log.md) (severity of conversion-ratio metrics at low conversion counts) can be decided from the data.

## 4. Evaluation types and rules (exact)

```python
@dataclass(frozen=True)
class Label:
    anomaly_id: str
    account: str
    campaign: str
    metric: str
    type: str
    start_date: date
    end_date: date
    expected_severity: str | None

@dataclass(frozen=True)
class Detection:
    account: str
    campaign: str
    metric: str
    rule: str
    metric_date: date
    run_date: date            # the simulated "today" when it was first raised
    severity: str

@dataclass
class MatchResult:
    matched: dict[str, list[Detection]]       # anomaly_id -> detections that match any of its labels
    unmatched: list[Detection]

@dataclass(frozen=True)
class Metrics:
    precision: float | None
    recall_all: float | None
    recall_major: float | None
    f1: float | None
    median_delay_days: float | None
    false_alarms_per_campaign_month: float
    severity_agreement: float | None
    user_false_positives: int
```

- **Match:** same account and campaign; (`detection.metric == label.metric`, or `label.type == "zero_out"` and `detection.rule == "zero_conversion"`); `label.start_date <= detection.metric_date <= effective_end + 1 day`, where `effective_end = min(end_date, start_date + 1 day)` for `level_shift` labels and `end_date` otherwise.
- **Alerts** = distinct `(account, campaign, metric_date)` among detections. An alert is a true positive if any of its detections matched.
- `precision` = TP alerts / all alerts (`None` if no alerts).
- `recall_all` = anomalies (distinct `anomaly_id`) with ≥ 1 match / all anomalies; `recall_major` = same restricted to anomalies whose labels have `expected_severity == "critical"`.
- `f1` = harmonic mean of precision and `recall_all`.
- **Delay** per matched anomaly = `(min run_date of its matches) − start_date` in days; `median_delay_days` over matched anomalies.
- `false_alarms_per_campaign_month` = unmatched alerts / `campaign_months`.
- `severity_agreement` = among matched anomalies with an expected severity, the share whose **highest** matched detection severity equals it.

## 5. Tests

### 5.1 Locked acceptance tests — create exactly, never edit

`backend/tests/acceptance/test_pr25_evaluation.py`

```python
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
    assert (row["method"], row["window_days"], float(row["threshold"])) == ("zscore", "14", 3.0)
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
```

### 5.2 Additional tests you must write

- `grid.py`: `default` has 36 points, `quick` has 1 with the documented defaults.
- Replay uses the grid point's settings (assert a stored detection's method in the temporary schema before it is dropped, or via a hook).
- Delay counts `run_date`, not `metric_date`.

## 6. Verify script — create exactly

`scripts/verify/pr-25.sh`

```bash
#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-25 verification =="

step "lint" make lint
step "all tests" make test
step "PR-25 locked tests" bash -c "cd backend && uv run pytest tests/acceptance/test_pr25_evaluation.py -q"
for m in synthetic_seasonal_v1 synthetic_small_v1 synthetic_shift_v1; do
  step "generate + validate $m" bash -c "cd backend && uv run anometrics data generate ../data/manifests/$m.yaml && uv run anometrics data validate ../data/manifests/$m.yaml"
done
[ -s docs/evaluation/evaluation-report.md ] && pass "evaluation report written" || fail "write docs/evaluation/evaluation-report.md"
grep -q "synthetic_v1" docs/evaluation/evaluation-report.md && pass "report covers synthetic_v1" || fail "report must cover synthetic_v1"
grep -qiE "limitation" docs/evaluation/evaluation-report.md && pass "report states limitations" || fail "add a limitations section"
info "full grid: run 'make eval' (slow) before writing the final numbers into the report"

echo "All PR-25 checks passed."
```

## 7. Manual checks before merge

| # | Check | Expected |
| --- | --- | --- |
| 1 | `bash scripts/verify/pr-25.sh` | All PASS |
| 2 | `make eval` (can take a while) | Results for every manifest; numbers in the report match the CSVs |
| 3 | Run `make eval` twice on the same commit | Identical CSVs |
| 4 | Readability review: a non-technical person reads 10 sampled alerts | Result recorded in the report |
| 5 | Decision log updated with chosen defaults and reasons | — |

## 8. PR description (paste)

> **PR-25 — Evaluation.** Matching and metrics per the manifest spec, isolated replay over a settings grid, CSV/Markdown outputs with provenance, stress datasets, evaluation report and evidence-based defaults. Linked: AN-100–AN-102, AN-107; closes AC-10.3 (full), AC-17.3, AC-29.1, AC-29.2. Tested: `bash scripts/verify/pr-25.sh` all PASS; `make eval` run on commit <sha>. Locked test changes: none.

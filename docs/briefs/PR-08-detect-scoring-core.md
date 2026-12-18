# PR-08 — Pure baseline selection and scoring

| Field | Value |
| --- | --- |
| Milestone | M2 Detection |
| Branch | `detect/scoring-core` |
| Backlog | AN-023, AN-024, AN-025 |
| Stories / requirements | US-10; FR-07 (rules 1–4); NFR-07 |
| Depends on | PR-02 |
| Size | M |

## 1. Goal

The mathematical core of detection as **pure functions** (no database, no network, no FastAPI): metric values, baseline window selection, centre/spread, spread floor and scoring — proven by unit and property-based tests, including the worked examples in `docs/detection/detection-method.md` §10.

## 2. Context

Read `docs/detection/detection-method.md` §2–§5 and §10 first. Import-linter already forbids `anometrics.detect` from importing DB/web/network packages.

## 3. Files

**Add**

| File | Responsibility |
| --- | --- |
| `backend/anometrics/detect/types.py` | Enums, dataclasses and constants — **exact, §4.1** |
| `backend/anometrics/detect/metrics.py` | `value(row: DayRow, metric: Metric) -> float \| None` |
| `backend/anometrics/detect/baseline.py` | `select_baseline(...)` — **§4.2** |
| `backend/anometrics/detect/scoring.py` | `centre_and_spread`, `spread_floor`, `Score`, `score_value` — **§4.3** |
| `backend/anometrics/detect/__init__.py` | Re-export the public names |
| `backend/tests/acceptance/test_pr08_scoring.py` | **Locked, §5.1** |
| `backend/tests/unit/detect/__init__.py`, `test_baseline_more.py`, `test_properties_more.py` | Your tests (§5.2) |
| `scripts/verify/pr-08.sh` | **Exact content, §6** |

**Modify**

| File | Change |
| --- | --- |
| `backend/pyproject.toml` | Add `numpy` if not present; coverage threshold for `anometrics/detect` enforced by the verify script (≥ 90%) |
| `docs/detection/detection-method.md` | Link each section to its function |
| `CHANGELOG.md` | Unreleased: "Pure detection core: baseline selection and scoring" |

## 4. Interfaces (exact)

### 4.1 `anometrics/detect/types.py`

```python
from __future__ import annotations
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

class Metric(StrEnum):
    COST = "cost"; CLICKS = "clicks"; IMPRESSIONS = "impressions"; CTR = "ctr"
    CPC = "cpc"; CONVERSIONS = "conversions"; CVR = "cvr"; CPA = "cpa"

class Direction(StrEnum):
    SPIKE = "spike"; DROP = "drop"

class Method(StrEnum):
    ZSCORE = "zscore"; MAD = "mad"

class SkipReason(StrEnum):
    INSUFFICIENT_HISTORY = "INSUFFICIENT_HISTORY"; LOW_VOLUME = "LOW_VOLUME"
    UNDEFINED = "UNDEFINED"; INACTIVE = "INACTIVE"

@dataclass(frozen=True, slots=True)
class DayRow:
    day: date
    impressions: float
    clicks: float
    cost: float            # currency units
    conversions: float
    is_filled: bool = False

@dataclass(frozen=True, slots=True)
class DetectionSettings:
    method: Method = Method.ZSCORE
    window_days: int = 14
    threshold: float = 3.0
    min_history_days: int = 7
    conversion_lag_days: int = 2
    min_impressions_ctr: float = 500
    min_clicks_cpc: float = 20
    min_clicks_cvr: float = 30
    min_conversions: float = 2
    min_cost: float = 1.0
    zero_conv_min_baseline: float = 3.0
    zero_conv_min_click_share: float = 0.5

@dataclass(frozen=True, slots=True)
class CampaignActivity:
    first_active_date: date | None
    inactive_from: date | None = None     # campaign not active on/after this day
    def active_on(self, day: date) -> bool:
        return (self.first_active_date is not None and day >= self.first_active_date
                and (self.inactive_from is None or day < self.inactive_from))

MAX_EXCLUDED = 3
RELATIVE_FLOOR = 0.05
MAD_SCALE = 1.4826
ABSOLUTE_FLOORS: dict[Metric, float] = {
    Metric.COST: 1.0, Metric.CLICKS: 1.0, Metric.IMPRESSIONS: 10.0, Metric.CONVERSIONS: 0.5,
    Metric.CTR: 0.001, Metric.CVR: 0.002, Metric.CPC: 0.0, Metric.CPA: 0.0,
}
```

### 4.2 `select_baseline`

```python
def select_baseline(series: Sequence[DayRow], metric: Metric, target: date,
                    flagged: AbstractSet[tuple[Metric, date]], settings: DetectionSettings,
                    activity: CampaignActivity) -> list[DayRow] | SkipReason: ...
```

- Candidates: rows with `target − 2·W ≤ day < target`, newest first, where `activity.active_on(day)` and `value(row, metric) is not None`.
- Walk newest → oldest; skip a row whose `(metric, day)` is in `flagged` **while fewer than `MAX_EXCLUDED` rows have been skipped**; otherwise take it; stop at `W` rows.
- Fewer than `min_history_days` rows → return `SkipReason.INSUFFICIENT_HISTORY`.
- Return the window in **chronological order** (oldest first).
- Filled rows (`is_filled=True`) are ordinary rows.

### 4.3 Scoring

```python
def centre_and_spread(values: Sequence[float], method: Method) -> tuple[float, float]: ...
    # zscore: (mean, sample standard deviation with n-1; 0.0 if n < 2)
    # mad:    (median, MAD_SCALE * median(|x - median|))

def spread_floor(metric: Metric, centre: float) -> float: ...
    # max(RELATIVE_FLOOR * abs(centre), ABSOLUTE_FLOORS[metric])

@dataclass(frozen=True, slots=True)
class Score:
    observed: float
    baseline: float
    spread: float
    spread_effective: float
    z: float
    ratio: float | None        # observed / baseline; None when baseline == 0
    direction: Direction       # SPIKE if observed > baseline else DROP

def score_value(observed: float, window_values: Sequence[float], metric: Metric,
                method: Method) -> Score: ...
    # spread_effective = max(spread, spread_floor(metric, baseline)); z = (observed - baseline) / spread_effective
```

## 5. Tests

### 5.1 Locked acceptance tests — create exactly, never edit

`backend/tests/acceptance/test_pr08_scoring.py`

```python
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
```

### 5.2 Additional tests you must write

- `test_baseline_more.py`: `W = 7` and `W = 28`; `min_history_days = 5`; series with duplicate days is rejected with `ValueError`.
- `test_properties_more.py`: P2 scale invariance and P3 shift invariance (generate cases where the floor does not bind — e.g. assert only when `spread > spread_floor` for both inputs), P4 flat series never exceeds threshold when the change is below `threshold × floor`.

## 6. Verify script — create exactly

`scripts/verify/pr-08.sh`

```bash
#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-08 verification =="

step "lint (incl. import contracts)" make lint
step "all tests" make test
step "PR-08 locked tests" bash -c "cd backend && uv run pytest tests/acceptance/test_pr08_scoring.py -q"
step "detect coverage >= 90%" bash -c "cd backend && uv run pytest tests/acceptance/test_pr08_scoring.py tests/unit/detect \
  --cov=anometrics.detect --cov-report=term-missing --cov-fail-under=90 -q"
! grep -rE "^(from|import) (sqlalchemy|fastapi|httpx|google|anometrics\.(db|api|repositories|services|jobs))" backend/anometrics/detect \
  && pass "detect package has no forbidden imports" || fail "forbidden import in anometrics/detect"

echo "All PR-08 checks passed."
```

## 7. Manual checks before merge

| # | Check | Expected |
| --- | --- | --- |
| 1 | `bash scripts/verify/pr-08.sh` | All PASS |
| 2 | Read `select_baseline` beside detection-method §4.1 | Same algorithm, step by step |

## 8. PR description (paste)

> **PR-08 — Detection core.** Pure metric values, baseline window selection (clean days, exclusion cap, look-back limit, activity), mean/SD and median/MAD scoring with spread floors; worked examples and property tests. Linked: AN-023–AN-025; closes AC-10.2, AC-10.4, AC-12.2 and the scoring part of AC-10.1. Tested: `bash scripts/verify/pr-08.sh` all PASS. Locked test changes: none.

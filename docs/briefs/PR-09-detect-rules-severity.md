# PR-09 — Volume rules, severity, zero-conversion rule, targets and retractions

| Field | Value |
| --- | --- |
| Milestone | M2 Detection |
| Branch | `detect/rules-severity` |
| Backlog | AN-026 – AN-029 |
| Stories / requirements | US-11, US-12, US-14; FR-07 (rules 5–6), FR-08, FR-09, FR-18 |
| Depends on | PR-08 |
| Size | M |

## 1. Goal

Turn scores into decisions for one campaign: what to skip and why, what to flag, how serious it is, the next-morning zero-conversion rule, which dates to score on a run, and which earlier anomalies to retract after revised data — all as pure functions.

## 2. Context

PR-08 provides `types`, `metrics.value`, `select_baseline`, `score_value`. Read `docs/detection/detection-method.md` §3.3, §5.4, §6, §7, §8, §9.

## 3. Files

**Add**

| File | Responsibility |
| --- | --- |
| `backend/anometrics/detect/rules.py` | `passes_min_volume` (§4.2) |
| `backend/anometrics/detect/severity.py` | `is_bad`, `severity_for` (§4.3) |
| `backend/anometrics/detect/zero_conversion.py` | `zero_conversion_anomaly` (§4.4) |
| `backend/anometrics/detect/engine.py` | `targets_for`, `score_campaign` (§4.5) |
| `backend/tests/acceptance/test_pr09_rules.py` | **Locked, §5.1** |
| `backend/tests/unit/detect/test_engine_more.py` | Your tests (§5.2) |
| `scripts/verify/pr-09.sh` | **Exact content, §6** |

**Modify**

| File | Change |
| --- | --- |
| `backend/anometrics/detect/types.py` | Add `Severity`, `Rule`, `Anomaly`, `Targets`, `ScoreResult` and constants (§4.1) |
| `backend/anometrics/detect/__init__.py` | Re-export new names |
| `docs/detection/detection-method.md` | Note any wording clarified during implementation |
| `CHANGELOG.md` | Unreleased: "Detection rules: volume, severity, zero-conversion, retractions" |

## 4. Interfaces and rules (exact)

### 4.1 Additions to `types.py`

```python
class Severity(StrEnum):
    INFO = "info"; WARNING = "warning"; CRITICAL = "critical"

class Rule(StrEnum):
    ZSCORE = "zscore"; MAD = "mad"; ZERO_CONVERSION = "zero_conversion"

@dataclass(frozen=True, slots=True)
class Anomaly:
    metric: Metric
    day: date
    direction: Direction
    rule: Rule
    method: Method
    observed: float
    baseline: float
    spread: float
    spread_effective: float
    z_score: float
    ratio: float | None
    threshold: float
    window_start: date
    window_end: date
    baseline_days: int
    severity: Severity

@dataclass(frozen=True, slots=True)
class Targets:
    metric_targets: tuple[tuple[Metric, date], ...]
    zero_conversion_dates: tuple[date, ...]

@dataclass
class ScoreResult:
    anomalies: list[Anomaly]
    retractions: list[tuple[Metric, date]]
    skips: list[tuple[Metric, date, SkipReason]]

VOLUME_METRICS = (Metric.COST, Metric.CLICKS, Metric.IMPRESSIONS, Metric.CTR, Metric.CPC)
CONVERSION_METRICS = (Metric.CONVERSIONS, Metric.CVR, Metric.CPA)
CRITICAL_Z = 6.0
CRITICAL_SPIKE_RATIO = 3.0
CRITICAL_DROP_RATIO = 0.2
RATIO_CRITICAL_METRICS = (Metric.COST, Metric.CLICKS, Metric.IMPRESSIONS, Metric.CONVERSIONS)
```

### 4.2 `passes_min_volume(metric, window: Sequence[DayRow], settings) -> bool`

Uses **means over the window**:

| Metric | True when |
| --- | --- |
| cost, clicks, impressions | mean cost ≥ `min_cost` |
| ctr | mean impressions ≥ `min_impressions_ctr` |
| cpc | mean clicks ≥ `min_clicks_cpc` |
| conversions | mean conversions ≥ `min_conversions` |
| cvr, cpa | mean clicks ≥ `min_clicks_cvr` **and** mean conversions ≥ `min_conversions` |

### 4.3 Severity

`is_bad(metric, direction)`: spike is bad for cost, clicks, impressions, cpc, cpa; drop is bad for cost, clicks, impressions, ctr, conversions, cvr. Everything else is good.

`severity_for(metric, direction, z, ratio)`:
- good direction → `INFO`
- bad and (`abs(z) >= CRITICAL_Z` or (metric in `RATIO_CRITICAL_METRICS` and ratio is not None and ((spike and ratio >= 3.0) or (drop and ratio <= 0.2)))) → `CRITICAL`
- otherwise bad → `WARNING`

### 4.4 `zero_conversion_anomaly(series, day, settings, activity, flagged) -> Anomaly | None`

Returns a `CRITICAL` anomaly (`metric=CONVERSIONS`, `rule=ZERO_CONVERSION`, `direction=DROP`, `observed=0.0`, `ratio=0.0`) when **all** hold:
1. `activity.active_on(day)` and a row for `day` exists with `conversions == 0`;
2. a settled baseline exists: `select_baseline(series, Metric.CONVERSIONS, day - timedelta(days=settings.conversion_lag_days - 1), flagged, settings, activity)` (i.e. only days `<= day − lag`) is a window, not a skip;
3. mean conversions over that window `>= zero_conv_min_baseline`;
4. clicks on `day` `>= zero_conv_min_click_share ×` mean clicks over that window.

`baseline` = mean conversions of the window (always the mean, for the message "usually about N a day"); `spread`/`spread_effective`/`z_score` computed with `settings.method` via `centre_and_spread`/`spread_floor`; `window_start/end`, `baseline_days`, `threshold` filled. Otherwise `None`.

### 4.5 Engine

```python
def targets_for(run_date: date, settings: DetectionSettings, dirty_dates: Iterable[date] = ()) -> Targets: ...
```
- `(m, run_date − 1)` for every volume metric;
- `(m, run_date − 1 − lag)` for every conversion metric;
- for each dirty date `d < run_date`: `(m, d)` for every volume metric, and for every conversion metric **only if** `d <= run_date − 1 − lag`;
- deduplicated, sorted by date then metric order of `Metric`;
- `zero_conversion_dates = (run_date − 1,)`.

```python
def score_campaign(series: Sequence[DayRow], *, targets: Targets,
                   flagged: AbstractSet[tuple[Metric, date]], settings: DetectionSettings,
                   activity: CampaignActivity) -> ScoreResult: ...
```
For each `(metric, day)` in `targets.metric_targets`:
1. not `activity.active_on(day)` or no row for `day` → skip `INACTIVE`;
2. `value(row, metric) is None` → skip `UNDEFINED`;
3. `select_baseline(...)` (with `flagged` minus the target itself) returns a skip → record it;
4. not `passes_min_volume` → skip `LOW_VOLUME`;
5. `score_value(...)`; if `abs(z) >= threshold` → anomaly (`rule = Rule(settings.method)`), severity from `severity_for`;
6. else, if `(metric, day) in flagged` → add to `retractions`.

Then for each date in `targets.zero_conversion_dates`: if `zero_conversion_anomaly(...)` returns an anomaly, add it **unless** an anomaly for `(CONVERSIONS, day)` is already in the result.

## 5. Tests

### 5.1 Locked acceptance tests — create exactly, never edit

`backend/tests/acceptance/test_pr09_rules.py`

```python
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
```

### 5.2 Additional tests you must write (`test_engine_more.py`)

- `mad` method produces `rule = Rule.MAD`.
- Dirty-date re-scoring can both add and retract anomalies in the same run.
- A conversion target (lagged) where conversions dropped 80% with normal clicks → `WARNING` or `CRITICAL` per the table.
- Info anomalies are produced for good-direction spikes.

## 6. Verify script — create exactly

`scripts/verify/pr-09.sh`

```bash
#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-09 verification =="

step "lint (incl. import contracts)" make lint
step "all tests" make test
step "PR-08 + PR-09 locked tests" bash -c "cd backend && uv run pytest tests/acceptance/test_pr08_scoring.py tests/acceptance/test_pr09_rules.py -q"
step "detect coverage >= 90%" bash -c "cd backend && uv run pytest tests/acceptance/test_pr08_scoring.py tests/acceptance/test_pr09_rules.py tests/unit/detect \
  --cov=anometrics.detect --cov-report=term-missing --cov-fail-under=90 -q"
! grep -rE "^(from|import) (sqlalchemy|fastapi|httpx|google|anometrics\.(db|api|repositories|services|jobs))" backend/anometrics/detect \
  && pass "detect package has no forbidden imports" || fail "forbidden import in anometrics/detect"

echo "All PR-09 checks passed."
```

## 7. Manual checks before merge

| # | Check | Expected |
| --- | --- | --- |
| 1 | `bash scripts/verify/pr-09.sh` | All PASS |
| 2 | Compare `severity.py` with detection-method §6 | Same table |

## 8. PR description (paste)

> **PR-09 — Detection rules.** Minimum-volume rules, bad-direction table and severity, next-morning zero-conversion rule, lag-aware targets, `score_campaign` with skips and retractions. Linked: AN-026–AN-029; closes AC-10.1, AC-11.1–AC-11.3, AC-12.1, AC-14.1 (library level). Tested: `bash scripts/verify/pr-09.sh` all PASS. Locked test changes: none.

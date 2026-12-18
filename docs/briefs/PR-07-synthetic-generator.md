# PR-07 — Synthetic data generator, anomaly injection and labels

| Field | Value |
| --- | --- |
| Milestone | M2 Detection |
| Branch | `data/synthetic-generator` |
| Backlog | AN-020, AN-021, AN-022 |
| Stories / requirements | US-28; FR-25 |
| Depends on | PR-05 (PR-06 merged is fine) |
| Size | L |

## 1. Goal

`anometrics data generate MANIFEST` creates a reproducible synthetic dataset (CSV), a ground-truth labels file and writes the checksum back into the manifest. Late-arriving conversions are simulated so that replays behave like the real API.

## 2. Context

Read `docs/data/dataset-manifest-spec.md` §5–§7 and `docs/data/data-sources.md` §3. Paths inside manifests are relative to the manifest file (PR-05).

## 3. Files

**Add**

| File | Responsibility |
| --- | --- |
| `backend/anometrics/datagen/__init__.py` | empty |
| `backend/anometrics/datagen/profiles.py` | `Profile` dataclass and loading of named profiles |
| `backend/anometrics/datagen/generator.py` | `generate(manifest) -> GeneratedDataset` (rows in memory) following spec §5.3; RNG `numpy.random.Generator(numpy.random.PCG64(seed))` only |
| `backend/anometrics/datagen/injection.py` | One function per anomaly type (spec §6.2), applied in manifest order **after** the budget cap |
| `backend/anometrics/datagen/lag.py` | Adds `conv_revealed_d0` … `conv_revealed_d3` (cumulative share of the final value per `lag_profile`, 2 decimals, `d3` equals the final value exactly) |
| `backend/anometrics/datagen/labels.py` | Writes the labels CSV (spec §7.1), one row per anomaly × expected metric, columns `anomaly_id,account,campaign,metric,type,start_date,end_date,expected_severity` |
| `backend/anometrics/datagen/writer.py` | Writes the CSV with columns named by `column_map` plus the four `conv_revealed_d*` columns, sorted by account, campaign, date; numbers: impressions/clicks/conversions as integers, money with 2 decimals; `\n` line endings; computes SHA-256; writes `checksum_sha256` back into the manifest **preserving comments and key order** (`ruamel.yaml`) |
| `data/manifests/synthetic_mini.yaml` | **Exact content, §4** |
| `data/manifests/synthetic_v1.yaml` | Main dataset per data-sources §3.3: 3 accounts, 12 campaigns, 120 days (2026-01-01 → 2026-04-30), weekly seasonality, 15 anomalies covering all 9 types; your design, following spec §6.3 |
| `data/labels/synthetic_mini.labels.csv`, `data/labels/synthetic_v1.labels.csv` | Generated and committed |
| `backend/tests/acceptance/test_pr07_generator.py` | **Locked, §5.1** |
| `backend/tests/unit/datagen/__init__.py`, `test_injection_types.py`, `test_profiles.py` | Your tests (§5.2) |
| `scripts/verify/pr-07.sh` | **Exact content, §6** |

**Modify**

| File | Change |
| --- | --- |
| `backend/pyproject.toml` | Add `numpy`, `ruamel.yaml` |
| `backend/anometrics/cli.py` | `data generate MANIFEST` → creates output folders as needed; prints dataset ID, rows, anomalies, checksum |
| `backend/anometrics/sources/csv_dataset.py` | Use `conv_revealed_d*` columns with `as_of` as specified in PR-05 §4.3 |
| `data/README.md` | Table of datasets (ID, purpose, size) and "How to generate" |
| `.gitignore` | Keep ignoring `data/raw/*`; labels for synthetic sets are committed |
| `docs/data/dataset-manifest-spec.md` | Final column names for lag snapshots |
| `CHANGELOG.md` | Unreleased: "Synthetic data generator with anomaly injection and labels" |

## 4. `data/manifests/synthetic_mini.yaml` — create exactly

```yaml
# Small synthetic dataset used by CI regression tests and the E2E seed.
schema_version: 1
dataset_id: synthetic_mini
title: Synthetic mini (CI regression and E2E seed)
description: 2 accounts x 3 campaigns x 45 days with 4 strong planted anomalies.
source: synthetic
licence:
  name: generated
  url: null
  allows_redistribution: true
  notes: Created by `anometrics data generate`
file:
  path: ../raw/synthetic_mini.csv
  format: csv
  delimiter: ","
  encoding: utf-8
  header: true
checksum_sha256: "0000000000000000000000000000000000000000000000000000000000000000"
date_range:
  start: 2026-01-01
  end: 2026-02-14
timezone: Asia/Kolkata
currency: INR
money_unit: units
column_map:
  metric_date: date
  account_external_id: account
  campaign_external_id: campaign
  campaign_name: campaign_name
  campaign_status: campaign_status
  impressions: impr
  clicks: clicks
  cost: spend
  conversions: conv
  conversion_value: revenue
accounts:
  - code: ACC1
    name: Décor Store
  - code: ACC2
    name: Client B Fitness
generator:
  seed: 7
  days: 45
  weekday_multipliers: [1.0, 1.02, 1.03, 1.0, 0.97, 0.85, 0.80]
  lag_profile: [0.70, 0.20, 0.07, 0.03]
  profiles:
    search_large:
      base_impressions: 20000
      trend_pct_per_30d: 2
      noise_cv: 0.06
      base_ctr: 0.03
      base_cpc: 9.5
      cpc_noise_sd: 0.05
      base_cvr: 0.03
      avg_order_value: 1800
      daily_budget: 8000
    search_mid:
      base_impressions: 12000
      trend_pct_per_30d: 0
      noise_cv: 0.08
      base_ctr: 0.035
      base_cpc: 8.0
      cpc_noise_sd: 0.06
      base_cvr: 0.03
      avg_order_value: 1500
      daily_budget: 5000
  accounts:
    - code: ACC1
      name: Décor Store
      currency: INR
      timezone: Asia/Kolkata
      campaigns:
        - {code: C1, name: Campaign X, profile: search_large}
        - {code: C2, name: Search - Brand, profile: search_large}
        - {code: C5, name: Search - Generic, profile: search_mid}
    - code: ACC2
      name: Client B Fitness
      currency: INR
      timezone: Asia/Kolkata
      campaigns:
        - {code: C3, name: Search - Memberships, profile: search_large}
        - {code: C4, name: Search - Trials, profile: search_large}
        - {code: C6, name: Search - Classes, profile: search_mid}
injected_anomalies:
  - {id: M01, account: ACC1, campaign: C1, type: budget_spike, start: 2026-01-25,
     params: {factor: 3.5}, expected_metrics: [cost, clicks, impressions],
     expected_severity: critical, note: Budget typo}
  - {id: M02, account: ACC1, campaign: C2, type: zero_out, start: 2026-01-30, duration_days: 2,
     expected_metrics: [conversions], expected_severity: critical, note: Tag removed in a site deploy}
  - {id: M03, account: ACC2, campaign: C3, type: cpc_spike, start: 2026-02-04,
     params: {factor: 2.5}, expected_metrics: [cpc, cost], note: Bid change}
  - {id: M04, account: ACC2, campaign: C4, type: delivery_stop, start: 2026-02-09,
     params: {factor: 0.05}, expected_metrics: [cost, clicks, impressions],
     expected_severity: critical, note: Campaign stopped delivering}
labels_file: ../labels/synthetic_mini.labels.csv
```

## 5. Tests

### 5.1 Locked acceptance tests — create exactly, never edit

`backend/tests/acceptance/test_pr07_generator.py`

```python
"""PR-07 acceptance tests: deterministic generation, injection effects, lag snapshots, labels."""
from __future__ import annotations

import csv
import hashlib
import shutil
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from statistics import mean

import pytest
import yaml
from typer.testing import CliRunner

from tests.helpers.db import REPO_ROOT

MINI = REPO_ROOT / "data" / "manifests" / "synthetic_mini.yaml"


def _copy_manifest(tmp_path: Path, seed: int | None = None) -> Path:
    manifests = tmp_path / "manifests"
    manifests.mkdir(parents=True, exist_ok=True)
    target = manifests / MINI.name
    shutil.copy(MINI, target)
    if seed is not None:
        data = yaml.safe_load(target.read_text())
        data["generator"]["seed"] = seed
        target.write_text(yaml.safe_dump(data, sort_keys=False))
    return target


def _generate(manifest: Path) -> None:
    from anometrics.cli import app

    result = CliRunner().invoke(app, ["data", "generate", str(manifest)])
    assert result.exit_code == 0, result.output


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _rows(tmp_path: Path) -> list[dict[str, str]]:
    with (tmp_path / "raw" / "synthetic_mini.csv").open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


@pytest.fixture
def generated(tmp_path):
    manifest = _copy_manifest(tmp_path)
    _generate(manifest)
    return tmp_path, manifest


def test_same_seed_gives_identical_file_and_checksum_written_back(tmp_path):
    first = _copy_manifest(tmp_path / "a")
    second = _copy_manifest(tmp_path / "b")
    _generate(first)
    _generate(second)
    file_a = tmp_path / "a" / "raw" / "synthetic_mini.csv"
    file_b = tmp_path / "b" / "raw" / "synthetic_mini.csv"
    assert _sha(file_a) == _sha(file_b)
    assert yaml.safe_load(first.read_text())["checksum_sha256"] == _sha(file_a)
    assert "# Small synthetic dataset" in first.read_text(), "comments must be preserved"


def test_different_seed_gives_different_file(tmp_path):
    a = _copy_manifest(tmp_path / "a")
    b = _copy_manifest(tmp_path / "b", seed=8)
    _generate(a)
    _generate(b)
    assert _sha(tmp_path / "a" / "raw" / "synthetic_mini.csv") != _sha(tmp_path / "b" / "raw" / "synthetic_mini.csv")


def test_generated_manifest_validates(generated):
    from anometrics.sources.manifest import validate_manifest

    _, manifest = generated
    assert validate_manifest(manifest) == []


def test_shape_columns_and_sanity(generated):
    tmp_path, _ = generated
    rows = _rows(tmp_path)
    assert len(rows) == 6 * 45
    expected = {"date", "account", "campaign", "campaign_name", "campaign_status", "impr", "clicks",
                "spend", "conv", "revenue", "conv_revealed_d0", "conv_revealed_d1",
                "conv_revealed_d2", "conv_revealed_d3"}
    assert expected <= set(rows[0])
    for r in rows:
        assert int(r["impr"]) >= 0 and int(r["clicks"]) >= 0 and float(r["spend"]) >= 0
        assert int(r["clicks"]) <= int(r["impr"])


def test_weekday_effect_is_visible(generated):
    tmp_path, _ = generated
    by_weekday = defaultdict(list)
    for r in _rows(tmp_path):
        if r["campaign"] in {"C5", "C6"}:
            by_weekday[date.fromisoformat(r["date"]).weekday()].append(int(r["impr"]))
    assert mean(by_weekday[6]) < mean(by_weekday[2])  # Sunday below Wednesday


def _series(rows, campaign, field):
    return {date.fromisoformat(r["date"]): float(r[field]) for r in rows if r["campaign"] == campaign}


def test_budget_spike_is_planted(generated):
    tmp_path, _ = generated
    spend = _series(_rows(tmp_path), "C1", "spend")
    day = date(2026, 1, 25)
    before = mean(spend[day - timedelta(days=k)] for k in range(1, 8))
    assert spend[day] / before > 2.5


def test_zero_out_sets_conversions_to_zero_but_keeps_clicks(generated):
    tmp_path, _ = generated
    rows = [r for r in _rows(tmp_path) if r["campaign"] == "C2"
            and r["date"] in {"2026-01-30", "2026-01-31"}]
    assert len(rows) == 2
    for r in rows:
        assert float(r["conv"]) == 0 and float(r["conv_revealed_d0"]) == 0
        assert int(r["clicks"]) > 100


def test_delivery_stop_drops_spend(generated):
    tmp_path, _ = generated
    spend = _series(_rows(tmp_path), "C4", "spend")
    day = date(2026, 2, 9)
    before = mean(spend[day - timedelta(days=k)] for k in range(1, 8))
    assert spend[day] < 0.2 * before


def test_lag_snapshots_are_cumulative(generated):
    tmp_path, _ = generated
    for r in _rows(tmp_path):
        d = [float(r[f"conv_revealed_d{k}"]) for k in range(4)]
        assert d[0] <= d[1] <= d[2] <= d[3]
        assert d[3] == pytest.approx(float(r["conv"]))


def test_replay_shows_late_conversions(generated):
    from anometrics.sources.csv_dataset import CsvDatasetSource

    _, manifest = generated
    day = date(2026, 1, 20)

    def conversions_seen(as_of):
        source = CsvDatasetSource(manifest, as_of=as_of)
        account = next(a for a in source.list_accounts() if a.external_id == "ACC1")
        rows = source.fetch_daily_metrics(account, day, day)
        return sum(float(r.conversions) for r in rows)

    next_morning = conversions_seen(day + timedelta(days=1))
    settled = conversions_seen(day + timedelta(days=5))
    assert next_morning < settled


def test_labels_file(generated):
    tmp_path, _ = generated
    with (tmp_path / "labels" / "synthetic_mini.labels.csv").open(newline="") as handle:
        labels = list(csv.DictReader(handle))
    assert len(labels) == 9
    assert {"anomaly_id", "account", "campaign", "metric", "type", "start_date", "end_date",
            "expected_severity"} <= set(labels[0])
    zero = [lab for lab in labels if lab["anomaly_id"] == "M02"]
    assert zero == [{**zero[0], "metric": "conversions", "start_date": "2026-01-30",
                     "end_date": "2026-01-31"}]


def test_committed_mini_labels_match_generation(generated):
    tmp_path, _ = generated
    committed = (REPO_ROOT / "data" / "labels" / "synthetic_mini.labels.csv").read_text()
    assert committed == (tmp_path / "labels" / "synthetic_mini.labels.csv").read_text()
```

### 5.2 Additional tests you must write

- `test_injection_types.py`: each of the 9 anomaly types changes exactly the intended columns on exactly the intended days (use a tiny in-memory manifest).
- `test_profiles.py`: profile loading errors (unknown profile name) produce a clear error.

## 6. Verify script — create exactly

`scripts/verify/pr-07.sh`

```bash
#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-07 verification =="

step "lint" make lint
step "all tests" make test
step "PR-07 locked tests" bash -c "cd backend && uv run pytest tests/acceptance/test_pr07_generator.py -q"

step "generate synthetic_mini" bash -c "cd backend && uv run anometrics data generate ../data/manifests/synthetic_mini.yaml"
h1="$(sha256sum data/raw/synthetic_mini.csv | cut -d' ' -f1)"
step "generate synthetic_mini again" bash -c "cd backend && uv run anometrics data generate ../data/manifests/synthetic_mini.yaml"
h2="$(sha256sum data/raw/synthetic_mini.csv | cut -d' ' -f1)"
expect_eq "deterministic output" "$h1" "$h2"
grep -q "$h1" data/manifests/synthetic_mini.yaml && pass "checksum written into manifest" || fail "checksum not written"
step "validate synthetic_mini" bash -c "cd backend && uv run anometrics data validate ../data/manifests/synthetic_mini.yaml"

step "generate synthetic_v1" bash -c "cd backend && uv run anometrics data generate ../data/manifests/synthetic_v1.yaml"
step "validate synthetic_v1" bash -c "cd backend && uv run anometrics data validate ../data/manifests/synthetic_v1.yaml"
n="$(($(wc -l < data/labels/synthetic_v1.labels.csv) - 1))"
[ "$n" -ge 15 ] && pass "synthetic_v1 has >= 15 label rows ($n)" || fail "synthetic_v1 labels too few ($n)"
types="$(cut -d, -f5 data/labels/synthetic_v1.labels.csv | tail -n +2 | sort -u | wc -l | tr -d ' ')"
expect_eq "synthetic_v1 covers all 9 anomaly types" "$types" "9"
git diff --quiet -- data/labels/ && pass "committed labels are up to date" || fail "labels changed after generation: commit them"

echo "All PR-07 checks passed."
```

## 7. Manual checks before merge

| # | Check | Expected |
| --- | --- | --- |
| 1 | `bash scripts/verify/pr-07.sh` | All PASS |
| 2 | Open `data/raw/synthetic_v1.csv` in a spreadsheet and chart one campaign's spend | Weekly pattern visible; planted spikes/drops visible on their dates |
| 3 | `git status` | No CSV under `data/raw/` staged; manifests and labels committed |

## 8. PR description (paste)

> **PR-07 — Synthetic generator.** Seeded generator with profiles, weekly seasonality, trend, noise, budget cap, 9 anomaly types, conversion-lag snapshots, labels and checksum write-back; manifests `synthetic_mini` and `synthetic_v1`. Linked: AN-020–AN-022; closes AC-28.1, AC-28.2. Tested: `bash scripts/verify/pr-07.sh` all PASS. Locked test changes: none.

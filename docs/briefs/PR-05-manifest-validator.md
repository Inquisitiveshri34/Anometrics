# PR-05 — Dataset manifest schema, validator and CSV adapter

| Field | Value |
| --- | --- |
| Milestone | M1 Data foundation |
| Branch | `data/manifest-validator` |
| Backlog | AN-012, AN-013 |
| Stories / requirements | US-06; FR-04 |
| Depends on | PR-04 |
| Size | M |

## 1. Goal

Any dataset described by a valid YAML manifest can be read as a stream of `MetricRow`s; invalid manifests fail early with precise, located error messages.

## 2. Context

Schema and DB test fixtures exist. Read `docs/data/dataset-manifest-spec.md` fully before starting.

**One rule changes from the spec, apply it and update the spec:** every path inside a manifest (`file.path`, `labels_file`) is **relative to the manifest file's own folder**. Example: `data/manifests/synthetic_v1.yaml` uses `file.path: ../raw/synthetic_v1.csv`.

## 3. Files

**Add**

| File | Content / responsibility |
| --- | --- |
| `backend/anometrics/sources/__init__.py` | empty |
| `backend/anometrics/sources/base.py` | Frozen, slotted dataclasses and protocol, **exact signatures in §4.1** |
| `backend/anometrics/sources/manifest.schema.json` | Full JSON Schema (draft 2020-12) for manifest v1, extending the excerpt in the spec: all top-level fields, `origin`, `licence` (`url` may be `null`), `file`, `column_map` (required keys `metric_date`, `account_external_id`, `campaign_external_id`, `impressions`, `clicks`, `cost`), `generator`, `injected_anomalies`, `labels_file`; `if source == synthetic then required generator`; `if source == public then required origin` |
| `backend/anometrics/sources/manifest.py` | `ManifestIssue`, `ManifestError`, `Manifest`, `validate_manifest`, `load_manifest` — **§4.2** |
| `backend/anometrics/sources/csv_dataset.py` | `CsvDatasetSource` — **§4.3** |
| `backend/anometrics/core/money.py` | `to_micros(value) -> int` (accepts `Decimal`, `str`, `int`, `float` via `Decimal(str(x))`; ROUND_HALF_EVEN); `from_micros(micros: int) -> Decimal` (normalised, e.g. `Decimal("12.5")`) |
| `backend/tests/helpers/datasets.py` | **Exact content, §5.1** |
| `backend/tests/acceptance/test_pr05_manifest.py` | **Locked, §5.2** |
| `backend/tests/unit/sources/__init__.py`, `test_manifest_more.py`, `test_csv_dataset_more.py` | Your extra tests (§5.3) |
| `scripts/verify/pr-05.sh` | **Exact content, §6** |

**Modify**

| File | Change |
| --- | --- |
| `backend/pyproject.toml` | Add `pyyaml`, `jsonschema`; include `anometrics/sources/manifest.schema.json` as package data |
| `backend/anometrics/cli.py` | Sub-app `data` with `validate MANIFEST`: prints `OK: <dataset_id> (<n> accounts, <m> campaigns, <r> rows)` and exits 0, or prints one line per issue `<CODE> <path>: <message>` and exits 1 |
| `docs/data/dataset-manifest-spec.md` | Paths relative to the manifest file; examples updated (`file.path: ../raw/…`, `labels_file: ../labels/…`); link to the schema file |
| `CHANGELOG.md` | Unreleased: "Dataset manifest validation and CSV source" |

## 4. Interfaces (must match exactly; locked tests use them)

### 4.1 `anometrics/sources/base.py`

```python
@dataclass(frozen=True, slots=True)
class AccountInfo:
    external_id: str
    name: str
    currency_code: str
    time_zone: str

@dataclass(frozen=True, slots=True)
class CampaignInfo:
    external_id: str
    name: str
    status: str                      # ENABLED | PAUSED | REMOVED | UNKNOWN
    channel_type: str | None = None

@dataclass(frozen=True, slots=True)
class MetricRow:
    account_external_id: str
    campaign_external_id: str
    metric_date: date
    impressions: int
    clicks: int
    cost_micros: int
    conversions: Decimal             # quantised to 4 decimal places
    conversion_value_micros: int

class SourceAdapter(Protocol):
    name: str                        # "dataset" | "google_ads"
    def list_accounts(self) -> list[AccountInfo]: ...
    def list_campaigns(self, account: AccountInfo) -> list[CampaignInfo]: ...
    def fetch_daily_metrics(self, account: AccountInfo, start: date, end: date) -> Iterator[MetricRow]: ...
    def earliest_date(self, account: AccountInfo) -> date | None: ...
```

### 4.2 `anometrics/sources/manifest.py`

```python
@dataclass(frozen=True)
class ManifestIssue:
    code: str      # MANIFEST_PARSE | MANIFEST_SCHEMA | MANIFEST_VALUE | FILE_MISSING | CHECKSUM_MISMATCH
                   # | COLUMN_MISSING | ROW_INVALID | ROW_DUPLICATE | ANOMALY_INVALID | LICENCE_RULE
    path: str      # dotted location, e.g. "column_map.metric_date", "injected_anomalies[0].start", "file"
    message: str   # human readable; ROW_* messages include "line <n>" (1-based, header = line 1)

class ManifestError(Exception):
    issues: list[ManifestIssue]

def validate_manifest(path: Path, *, check_file: bool = True) -> list[ManifestIssue]: ...
def load_manifest(path: Path, *, check_file: bool = True) -> Manifest: ...   # raises ManifestError

class Manifest:          # typed view of the YAML (dataclass or Pydantic model)
    path: Path           # the manifest file
    dataset_id: str
    source: str
    timezone: str
    currency: str
    money_unit: str      # "units" | "micros"
    date_range_start: date
    date_range_end: date
    column_map: dict[str, str]
    data_file: Path      # resolved absolute path of file.path
    labels_file: Path | None
    injected_anomalies: list[dict]
    raw: dict            # the parsed YAML
```

YAML parsers turn unquoted dates (`start: 2026-01-01`) into `date` objects; normalise every `date`/`datetime` value to an ISO string before JSON-Schema validation, so quoted and unquoted dates are both accepted.

Validation order: V1 parse → V2 schema (report every schema error, path = dotted location of the missing/invalid field; for a missing required key the path is `parent.key`) → V3/V4/V10 values → if `check_file`: V5 file + checksum → V6 columns (path `column_map.<field>`) → V7 rows (max 20 reported) → V8 duplicates → V9 anomalies → V11 licence. Stop after V2 if the schema is invalid.

### 4.3 `anometrics/sources/csv_dataset.py`

```python
class CsvDatasetSource:
    name = "dataset"
    def __init__(self, manifest_path: Path, *, as_of: date | None = None) -> None: ...
```

- Loads and validates the manifest (raises `ManifestError`).
- Rows with `metric_date >= as_of` are invisible when `as_of` is given.
- Accounts: one `AccountInfo` per distinct account code; `name` from the optional manifest `accounts` list (`code`, `name`), else the code; currency/time zone from the manifest (or per-account overrides).
- Campaigns: one `CampaignInfo` per campaign of the account; `name` from the most recent visible row's `campaign_name` (else the code); `status` from the most recent visible row's `campaign_status` (else `ENABLED`).
- `fetch_daily_metrics(account, start, end)` yields visible rows with `start <= date <= end`, money converted with `to_micros` (or used as-is if `money_unit: micros`), conversions `Decimal` quantised to `0.0001`; missing optional columns → 0.
- If the CSV has `conv_revealed_d0`…`conv_revealed_d3` columns (added in PR-07) and `as_of` is set, conversions for a row dated `d` are taken from `conv_revealed_dK` where `K = min(3, (as_of - d).days - 1)`; otherwise from the main conversions column. (PR-07 tests this.)
- `earliest_date(account)` = first visible date for that account, or `None`.

## 5. Tests

### 5.1 Dataset helper — create exactly

`backend/tests/helpers/datasets.py`

```python
"""Build small CSV datasets + manifests for tests."""
from __future__ import annotations

import csv
import hashlib
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import yaml

VARIATION = (1.00, 1.04, 0.97, 1.02, 0.99, 1.03, 0.96)
COLUMNS = ["date", "account", "campaign", "campaign_name", "campaign_status",
           "impr", "clicks", "spend", "conv", "revenue"]
DELETE = object()


def daily_rows(account: str, campaign: str, start: date, days: int, *,
               impressions: int = 10_000, clicks: int = 400, spend: float = 3880.0,
               conv: float = 12.0, revenue: float = 21_600.0, name: str | None = None,
               status: str = "ENABLED", overrides: dict[date, dict[str, Any]] | None = None,
               skip: set[date] | None = None) -> list[dict[str, Any]]:
    """Deterministic daily rows with a small repeating variation (so spread > 0)."""
    rows: list[dict[str, Any]] = []
    for i in range(days):
        day = start + timedelta(days=i)
        if skip and day in skip:
            continue
        f = VARIATION[i % len(VARIATION)]
        row: dict[str, Any] = {
            "date": day.isoformat(), "account": account, "campaign": campaign,
            "campaign_name": name or campaign, "campaign_status": status,
            "impr": round(impressions * f), "clicks": round(clicks * f),
            "spend": round(spend * f, 2), "conv": round(conv * f, 2),
            "revenue": round(revenue * f, 2),
        }
        if overrides and day in overrides:
            row.update(overrides[day])
        rows.append(row)
    return rows


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _merge(base: dict[str, Any], changes: dict[str, Any]) -> dict[str, Any]:
    for key, value in changes.items():
        if value is DELETE:
            base.pop(key, None)
        elif isinstance(value, dict) and isinstance(base.get(key), dict):
            _merge(base[key], value)
        else:
            base[key] = value
    return base


def write_dataset(directory: Path, rows: list[dict[str, Any]], *, dataset_id: str = "test_dataset",
                  timezone: str = "Asia/Kolkata", currency: str = "INR",
                  injected_anomalies: list[dict[str, Any]] | None = None,
                  extra_columns: list[str] | None = None,
                  manifest_overrides: dict[str, Any] | None = None) -> Path:
    """Write <dataset_id>.csv and <dataset_id>.yaml into `directory`; return the manifest path."""
    directory.mkdir(parents=True, exist_ok=True)
    csv_path = directory / f"{dataset_id}.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS + list(extra_columns or []),
                                lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    dates = sorted(str(r["date"]) for r in rows)
    manifest: dict[str, Any] = {
        "schema_version": 1,
        "dataset_id": dataset_id,
        "title": f"Test dataset {dataset_id}",
        "description": "Built by tests/helpers/datasets.py",
        "source": "public",
        "origin": {"publisher": "anometrics-tests", "url": "https://example.com/anometrics-tests",
                   "retrieved_on": dates[0], "citation": "Test fixture"},
        "licence": {"name": "generated", "url": None, "allows_redistribution": True,
                    "notes": "test fixture"},
        "file": {"path": csv_path.name, "format": "csv", "delimiter": ",",
                 "encoding": "utf-8", "header": True},
        "checksum_sha256": sha256_of(csv_path),
        "date_range": {"start": dates[0], "end": dates[-1]},
        "timezone": timezone,
        "currency": currency,
        "money_unit": "units",
        "column_map": {
            "metric_date": "date", "account_external_id": "account",
            "campaign_external_id": "campaign", "campaign_name": "campaign_name",
            "campaign_status": "campaign_status", "impressions": "impr", "clicks": "clicks",
            "cost": "spend", "conversions": "conv", "conversion_value": "revenue",
        },
        "injected_anomalies": injected_anomalies or [],
    }
    if manifest_overrides:
        _merge(manifest, manifest_overrides)
    manifest_path = directory / f"{dataset_id}.yaml"
    manifest_path.write_text(yaml.safe_dump(manifest, sort_keys=False), encoding="utf-8")
    return manifest_path
```

### 5.2 Locked acceptance tests — create exactly, never edit

`backend/tests/acceptance/test_pr05_manifest.py`

```python
"""PR-05 acceptance tests: manifest validation (V1-V11), CSV source, money helpers, CLI."""
from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from typer.testing import CliRunner

from tests.helpers.datasets import DELETE, daily_rows, write_dataset

START = date(2026, 1, 1)


def _rows(days=20):
    return daily_rows("ACC1", "C1", START, days) + daily_rows("ACC1", "C2", START, days, spend=1200.0)


def _codes(issues):
    return {(i.code, i.path) for i in issues}


def test_valid_manifest_has_no_issues(tmp_path):
    from anometrics.sources.manifest import load_manifest, validate_manifest

    path = write_dataset(tmp_path, _rows())
    assert validate_manifest(path) == []
    manifest = load_manifest(path)
    assert manifest.dataset_id == "test_dataset"
    assert manifest.data_file == (tmp_path / "test_dataset.csv").resolve()
    assert manifest.date_range_start == START


def test_missing_required_column_map_key(tmp_path):
    from anometrics.sources.manifest import validate_manifest

    path = write_dataset(tmp_path, _rows(), manifest_overrides={"column_map": {"metric_date": DELETE}})
    assert ("MANIFEST_SCHEMA", "column_map.metric_date") in _codes(validate_manifest(path))


def test_invalid_timezone(tmp_path):
    from anometrics.sources.manifest import validate_manifest

    path = write_dataset(tmp_path, _rows(), manifest_overrides={"timezone": "Mars/Olympus_Mons"})
    assert ("MANIFEST_VALUE", "timezone") in _codes(validate_manifest(path))


def test_start_after_end(tmp_path):
    from anometrics.sources.manifest import validate_manifest

    path = write_dataset(tmp_path, _rows(),
                         manifest_overrides={"date_range": {"start": "2026-02-01", "end": "2026-01-01"}})
    assert ("MANIFEST_VALUE", "date_range") in _codes(validate_manifest(path))


def test_missing_data_file(tmp_path):
    from anometrics.sources.manifest import validate_manifest

    path = write_dataset(tmp_path, _rows())
    (tmp_path / "test_dataset.csv").unlink()
    assert "FILE_MISSING" in {i.code for i in validate_manifest(path)}


def test_checksum_mismatch(tmp_path):
    from anometrics.sources.manifest import validate_manifest

    path = write_dataset(tmp_path, _rows())
    csv_file = tmp_path / "test_dataset.csv"
    csv_file.write_text(csv_file.read_text().replace("3880.0", "3881.0", 1))
    assert "CHECKSUM_MISMATCH" in {i.code for i in validate_manifest(path)}


def test_mapped_column_missing_from_csv(tmp_path):
    from anometrics.sources.manifest import validate_manifest

    path = write_dataset(tmp_path, _rows(), manifest_overrides={"column_map": {"cost": "spend_total"}})
    assert ("COLUMN_MISSING", "column_map.cost") in _codes(validate_manifest(path))


def test_negative_value_reports_line_number(tmp_path):
    from anometrics.sources.manifest import validate_manifest

    rows = _rows()
    rows[1]["clicks"] = -5  # second data row -> line 3 of the file
    path = write_dataset(tmp_path, rows)
    issues = [i for i in validate_manifest(path) if i.code == "ROW_INVALID"]
    assert issues and "line 3" in issues[0].message


def test_duplicate_rows(tmp_path):
    from anometrics.sources.manifest import validate_manifest

    rows = _rows()
    rows.append(dict(rows[0]))
    path = write_dataset(tmp_path, rows)
    assert "ROW_DUPLICATE" in {i.code for i in validate_manifest(path)}


def test_anomaly_outside_date_range(tmp_path):
    from anometrics.sources.manifest import validate_manifest

    anomaly = {"id": "A01", "account": "ACC1", "campaign": "C1", "type": "budget_spike",
               "start": "2026-05-03", "params": {"factor": 3.0}, "expected_metrics": ["cost"]}
    path = write_dataset(tmp_path, _rows(), injected_anomalies=[anomaly])
    assert ("ANOMALY_INVALID", "injected_anomalies[0].start") in _codes(validate_manifest(path))


def test_synthetic_source_requires_generator(tmp_path):
    from anometrics.sources.manifest import validate_manifest

    path = write_dataset(tmp_path, _rows(), manifest_overrides={"source": "synthetic", "origin": DELETE})
    assert "MANIFEST_SCHEMA" in {i.code for i in validate_manifest(path)}


def test_load_manifest_raises_with_issues(tmp_path):
    from anometrics.sources.manifest import ManifestError, load_manifest

    path = write_dataset(tmp_path, _rows(), manifest_overrides={"timezone": "Nowhere/Land"})
    with pytest.raises(ManifestError) as excinfo:
        load_manifest(path)
    assert excinfo.value.issues


def test_csv_source_accounts_campaigns_and_rows(tmp_path):
    from anometrics.sources.csv_dataset import CsvDatasetSource

    source = CsvDatasetSource(write_dataset(tmp_path, _rows()))
    accounts = source.list_accounts()
    assert [a.external_id for a in accounts] == ["ACC1"]
    assert accounts[0].currency_code == "INR" and accounts[0].time_zone == "Asia/Kolkata"
    assert sorted(c.external_id for c in source.list_campaigns(accounts[0])) == ["C1", "C2"]
    rows = list(source.fetch_daily_metrics(accounts[0], START, date(2026, 1, 20)))
    assert len(rows) == 40
    first = next(r for r in rows if r.campaign_external_id == "C1" and r.metric_date == START)
    assert first.cost_micros == 3_880_000_000
    assert first.conversions == Decimal("12.0000")
    assert first.conversion_value_micros == 21_600_000_000
    assert source.earliest_date(accounts[0]) == START


def test_csv_source_as_of_hides_today_and_later(tmp_path):
    from anometrics.sources.csv_dataset import CsvDatasetSource

    source = CsvDatasetSource(write_dataset(tmp_path, _rows()), as_of=date(2026, 1, 11))
    account = source.list_accounts()[0]
    rows = list(source.fetch_daily_metrics(account, START, date(2026, 12, 31)))
    assert max(r.metric_date for r in rows) == date(2026, 1, 10)
    assert len(rows) == 20


def test_csv_source_campaign_status_from_latest_row(tmp_path):
    from anometrics.sources.csv_dataset import CsvDatasetSource

    rows = daily_rows("ACC1", "C1", START, 5) + daily_rows("ACC1", "C2", START, 5, status="PAUSED")
    source = CsvDatasetSource(write_dataset(tmp_path, rows))
    statuses = {c.external_id: c.status for c in source.list_campaigns(source.list_accounts()[0])}
    assert statuses == {"C1": "ENABLED", "C2": "PAUSED"}


def test_money_helpers():
    from anometrics.core.money import from_micros, to_micros

    assert to_micros(Decimal("12.5")) == 12_500_000
    assert to_micros("3880") == 3_880_000_000
    assert to_micros(Decimal("0.0000005")) == 0       # half-even rounds to even (0)
    assert to_micros(Decimal("0.0000015")) == 2       # half-even rounds to even (2)
    assert from_micros(12_500_000) == Decimal("12.5")


def test_cli_validate_ok_and_failure(tmp_path):
    from anometrics.cli import app

    runner = CliRunner()
    good = write_dataset(tmp_path / "good", _rows())
    result = runner.invoke(app, ["data", "validate", str(good)])
    assert result.exit_code == 0, result.output
    assert result.output.startswith("OK: test_dataset")

    bad = write_dataset(tmp_path / "bad", _rows(), manifest_overrides={"column_map": {"metric_date": DELETE}})
    result = runner.invoke(app, ["data", "validate", str(bad)])
    assert result.exit_code == 1
    assert "column_map.metric_date" in result.output
```

### 5.3 Additional tests you must write

- Every remaining V-rule not covered above (V10 lag profile sum, V11 licence rule, `MANIFEST_PARSE` on broken YAML).
- CSV source: extra columns produce a warning, not an error; `money_unit: micros` is respected; missing optional `conv`/`revenue` columns → zeros.

## 6. Verify script — create exactly

`scripts/verify/pr-05.sh`

```bash
#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-05 verification =="

step "lint" make lint
step "all tests" make test
step "PR-05 locked tests" bash -c "cd backend && uv run pytest tests/acceptance/test_pr05_manifest.py -q"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
(cd backend && uv run python - "$TMP" <<'PY'
import sys
from datetime import date
from pathlib import Path
from tests.helpers.datasets import DELETE, daily_rows, write_dataset
out = Path(sys.argv[1])
rows = daily_rows("ACC1", "C1", date(2026, 1, 1), 20)
write_dataset(out / "good", rows, dataset_id="tiny_valid")
write_dataset(out / "bad", rows, dataset_id="tiny_bad", manifest_overrides={"column_map": {"metric_date": DELETE}})
PY
)
out="$(cd backend && uv run anometrics data validate "$TMP/good/tiny_valid.yaml")"
expect_contains "CLI validates a good manifest" "$out" "OK: tiny_valid (1 accounts, 1 campaigns, 20 rows)"
set +e; out="$(cd backend && uv run anometrics data validate "$TMP/bad/tiny_bad.yaml" 2>&1)"; code=$?; set -e
expect_eq "CLI exit code for a bad manifest" "$code" "1"
expect_contains "CLI names the bad field" "$out" "column_map.metric_date"

echo "All PR-05 checks passed."
```

## 7. Manual checks before merge

| # | Check | Expected |
| --- | --- | --- |
| 1 | `bash scripts/verify/pr-05.sh` | All PASS |
| 2 | Read the error output for 3 different broken manifests | Each message says what is wrong and where |
| 3 | `docs/data/dataset-manifest-spec.md` | Paths described as relative to the manifest file |

## 8. PR description (paste)

> **PR-05 — Manifest validation and CSV source.** JSON Schema + validator V1–V11 with located issues, `CsvDatasetSource` with `as_of`, money helpers, `anometrics data validate`. Linked: AN-012, AN-013; closes AC-06.2, AC-06.3. Tested: `bash scripts/verify/pr-05.sh` all PASS. Locked test changes: none.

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

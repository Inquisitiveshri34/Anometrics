"""Extra manifest validation tests: rules not covered by the locked acceptance tests."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import yaml

from anometrics.sources.manifest import ManifestError, load_manifest, validate_manifest
from tests.helpers.datasets import DELETE, daily_rows, write_dataset

START = date(2026, 1, 1)


def _rows(days: int = 10) -> list[dict[str, object]]:
    return daily_rows("ACC1", "C1", START, days)


def _generator(days: int = 10, lag: list[float] | None = None) -> dict[str, object]:
    return {
        "seed": 1,
        "days": days,
        "lag_profile": lag or [0.7, 0.2, 0.07, 0.03],
        "accounts": [{"code": "ACC1", "campaigns": [{"code": "C1"}]}],
    }


def _codes(issues: list) -> set[tuple[str, str]]:
    return {(i.code, i.path) for i in issues}


def test_broken_yaml_is_a_parse_issue(tmp_path: Path) -> None:
    path = tmp_path / "broken.yaml"
    path.write_text("dataset_id: [unclosed\n  - nope: : :\n", encoding="utf-8")
    issues = validate_manifest(path)
    assert [i.code for i in issues] == ["MANIFEST_PARSE"]
    assert "line" in issues[0].message


def test_non_mapping_and_missing_file_are_parse_issues(tmp_path: Path) -> None:
    listing = tmp_path / "list.yaml"
    listing.write_text("- a\n- b\n", encoding="utf-8")
    assert validate_manifest(listing)[0].code == "MANIFEST_PARSE"
    assert validate_manifest(tmp_path / "absent.yaml")[0].code == "MANIFEST_PARSE"


def test_wrong_schema_version_is_a_parse_issue(tmp_path: Path) -> None:
    path = write_dataset(tmp_path, _rows(), manifest_overrides={"schema_version": 2})
    assert ("MANIFEST_PARSE", "schema_version") in _codes(validate_manifest(path))


def test_unquoted_yaml_dates_are_accepted(tmp_path: Path) -> None:
    path = write_dataset(tmp_path, _rows())
    text = path.read_text(encoding="utf-8")
    text = text.replace("start: '2026-01-01'", "start: 2026-01-01").replace(
        "end: '2026-01-10'", "end: 2026-01-10"
    )
    path.write_text(text, encoding="utf-8")
    assert isinstance(yaml.safe_load(text)["date_range"]["start"], date)
    assert validate_manifest(path) == []


def test_every_schema_error_is_reported(tmp_path: Path) -> None:
    path = write_dataset(
        tmp_path,
        _rows(),
        manifest_overrides={
            "title": DELETE,
            "dataset_id": "Bad Id",
            "column_map": {"clicks": DELETE},
        },
    )
    codes = _codes(validate_manifest(path))
    assert ("MANIFEST_SCHEMA", "title") in codes
    assert ("MANIFEST_SCHEMA", "dataset_id") in codes
    assert ("MANIFEST_SCHEMA", "column_map.clicks") in codes


def test_public_source_requires_origin(tmp_path: Path) -> None:
    path = write_dataset(tmp_path, _rows(), manifest_overrides={"origin": DELETE})
    assert ("MANIFEST_SCHEMA", "origin") in _codes(validate_manifest(path))


def test_licence_url_may_be_null(tmp_path: Path) -> None:
    path = write_dataset(tmp_path, _rows(), manifest_overrides={"licence": {"url": None}})
    assert validate_manifest(path) == []


def test_invalid_currency_code(tmp_path: Path) -> None:
    path = write_dataset(tmp_path, _rows(), currency="rupees")
    assert any(i.path == "currency" for i in validate_manifest(path))


def test_generator_days_must_match_range(tmp_path: Path) -> None:
    overrides = {"source": "synthetic", "origin": DELETE, "generator": _generator(days=99)}
    path = write_dataset(tmp_path, _rows(), manifest_overrides=overrides)
    assert ("MANIFEST_VALUE", "generator.days") in _codes(validate_manifest(path))


def test_lag_profile_must_sum_to_one(tmp_path: Path) -> None:
    overrides = {
        "source": "synthetic",
        "origin": DELETE,
        "generator": _generator(lag=[0.5, 0.2, 0.1]),
    }
    path = write_dataset(tmp_path, _rows(), manifest_overrides=overrides)
    assert ("MANIFEST_VALUE", "generator.lag_profile") in _codes(validate_manifest(path))


def test_lag_profile_tolerance(tmp_path: Path) -> None:
    overrides = {
        "source": "synthetic",
        "origin": DELETE,
        "generator": _generator(lag=[0.7, 0.2, 0.0705, 0.03]),
    }
    path = write_dataset(tmp_path, _rows(), manifest_overrides=overrides)
    assert validate_manifest(path) == []


def test_licence_rule_for_non_redistributable_data(tmp_path: Path) -> None:
    licence = {"allows_redistribution": False}
    outside = write_dataset(
        tmp_path / "elsewhere", _rows(), manifest_overrides={"licence": licence}
    )
    assert ("LICENCE_RULE", "licence.allows_redistribution") in _codes(validate_manifest(outside))
    inside = write_dataset(
        tmp_path / "data" / "raw", _rows(), manifest_overrides={"licence": licence}
    )
    assert validate_manifest(inside) == []


def test_licence_rule_with_relative_path_into_data_raw(tmp_path: Path) -> None:
    (tmp_path / "data" / "raw").mkdir(parents=True)
    (tmp_path / "data" / "manifests").mkdir(parents=True)
    path = write_dataset(
        tmp_path / "data" / "manifests",
        _rows(),
        manifest_overrides={"licence": {"allows_redistribution": False}},
    )
    csv_file = path.parent / "test_dataset.csv"
    csv_file.rename(tmp_path / "data" / "raw" / "test_dataset.csv")
    manifest = yaml.safe_load(path.read_text(encoding="utf-8"))
    manifest["file"]["path"] = "../raw/test_dataset.csv"
    path.write_text(yaml.safe_dump(manifest, sort_keys=False), encoding="utf-8")
    assert validate_manifest(path) == []
    assert (
        load_manifest(path).data_file == (tmp_path / "data" / "raw" / "test_dataset.csv").resolve()
    )


def test_paths_are_relative_to_the_manifest_folder(tmp_path: Path) -> None:
    path = write_dataset(tmp_path / "manifests", _rows())
    (tmp_path / "raw").mkdir()
    (tmp_path / "manifests" / "test_dataset.csv").rename(tmp_path / "raw" / "test_dataset.csv")
    assert "FILE_MISSING" in {i.code for i in validate_manifest(path)}
    manifest = yaml.safe_load(path.read_text(encoding="utf-8"))
    manifest["file"]["path"] = "../raw/test_dataset.csv"
    path.write_text(yaml.safe_dump(manifest, sort_keys=False), encoding="utf-8")
    assert validate_manifest(path) == []


def test_row_problems_are_located_and_capped(tmp_path: Path) -> None:
    rows = daily_rows("ACC1", "C1", START, 30)
    for row in rows:
        row["clicks"] = -1
    path = write_dataset(tmp_path, rows)
    row_issues = [i for i in validate_manifest(path) if i.code == "ROW_INVALID"]
    located = [i for i in row_issues if i.message.startswith("line ")]
    assert len(located) == 20
    assert located[0].message.startswith("line 2:")
    assert "more row problems" in row_issues[-1].message


def test_row_date_outside_range_and_bad_values(tmp_path: Path) -> None:
    rows = _rows()
    rows[0]["date"] = "2027-01-01"
    rows[1]["impr"] = "lots"
    rows[2]["account"] = ""
    path = write_dataset(tmp_path, rows, manifest_overrides={"date_range": {"end": "2026-01-10"}})
    messages = [i.message for i in validate_manifest(path) if i.code == "ROW_INVALID"]
    assert any("line 2" in m and "outside date_range" in m for m in messages)
    assert any("line 3" in m and "not a number" in m for m in messages)
    assert any("line 4" in m and "is empty" in m for m in messages)


def test_anomaly_unknown_campaign_duplicate_id_and_overrun(tmp_path: Path) -> None:
    base = {"type": "budget_spike", "params": {"factor": 3.0}, "expected_metrics": ["cost"]}
    anomalies = [
        {
            "id": "A01",
            "account": "ACC1",
            "campaign": "C1",
            "start": "2026-01-09",
            "duration_days": 5,
            **base,
        },
        {"id": "A01", "account": "ACC1", "campaign": "NOPE", "start": "2026-01-02", **base},
        {"id": "A03", "account": "XXX", "campaign": "C1", "start": "2026-01-02", **base},
    ]
    path = write_dataset(tmp_path, _rows(), injected_anomalies=anomalies)
    codes = _codes(validate_manifest(path))
    assert ("ANOMALY_INVALID", "injected_anomalies[0].duration_days") in codes
    assert ("ANOMALY_INVALID", "injected_anomalies[1].id") in codes
    assert ("ANOMALY_INVALID", "injected_anomalies[1].campaign") in codes
    assert ("ANOMALY_INVALID", "injected_anomalies[2].account") in codes


def test_unknown_anomaly_type_is_a_schema_issue(tmp_path: Path) -> None:
    anomaly = {
        "id": "A01",
        "account": "ACC1",
        "campaign": "C1",
        "type": "bogus",
        "start": "2026-01-02",
        "expected_metrics": ["cost"],
    }
    path = write_dataset(tmp_path, _rows(), injected_anomalies=[anomaly])
    assert ("MANIFEST_SCHEMA", "injected_anomalies[0].type") in _codes(validate_manifest(path))


def test_check_file_false_skips_file_rules(tmp_path: Path) -> None:
    path = write_dataset(tmp_path, _rows())
    (tmp_path / "test_dataset.csv").unlink()
    assert validate_manifest(path, check_file=False) == []
    assert load_manifest(path, check_file=False).dataset_id == "test_dataset"


def test_manifest_error_message_lists_issues(tmp_path: Path) -> None:
    path = write_dataset(tmp_path, _rows(), manifest_overrides={"timezone": "Nowhere/Land"})
    try:
        load_manifest(path)
    except ManifestError as error:
        assert "MANIFEST_VALUE timezone:" in str(error)
    else:
        raise AssertionError("expected ManifestError")


def test_labels_file_required_when_anomalies_listed(tmp_path: Path) -> None:
    anomaly = {
        "id": "A01",
        "account": "ACC1",
        "campaign": "C1",
        "type": "budget_spike",
        "start": "2026-01-02",
        "params": {"factor": 3.0},
        "expected_metrics": ["cost"],
    }
    missing = write_dataset(tmp_path / "missing", _rows(), injected_anomalies=[anomaly])
    issues = validate_manifest(missing)
    assert ("ANOMALY_INVALID", "labels_file") in _codes(issues)

    present = write_dataset(
        tmp_path / "present",
        _rows(),
        injected_anomalies=[anomaly],
        manifest_overrides={"labels_file": "../labels/test_dataset.labels.csv"},
    )
    assert validate_manifest(present) == []

    none_listed = write_dataset(tmp_path / "none", _rows())
    assert ("ANOMALY_INVALID", "labels_file") not in _codes(validate_manifest(none_listed))

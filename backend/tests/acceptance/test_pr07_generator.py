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

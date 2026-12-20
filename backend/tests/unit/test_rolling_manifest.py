"""Rolling manifests (`date_range: {rolling_days, end: yesterday}`) resolve per day."""

from __future__ import annotations

import shutil
from datetime import date

import pytest
from typer.testing import CliRunner

from anometrics.core.rolling import is_rolling, resolve_rolling
from tests.helpers.db import REPO_ROOT

DEMO = REPO_ROOT / "data" / "manifests" / "demo_live.yaml"


@pytest.fixture
def manifest(tmp_path):
    (tmp_path / "manifests").mkdir()
    target = tmp_path / "manifests" / "demo_live.yaml"
    shutil.copy(DEMO, target)
    return target


def _invoke(*args):
    from anometrics.cli import app

    return CliRunner().invoke(app, [str(a) for a in args])


def test_resolve_places_anomalies_relative_to_the_end():
    data = {
        "date_range": {"rolling_days": 30, "end": "yesterday"},
        "generator": {"seed": 5, "days": 30},
        "injected_anomalies": [{"id": "A", "days_before_end": 5}],
    }
    assert is_rolling(data)
    out = resolve_rolling(data, date(2026, 12, 17))
    assert out["date_range"] == {"start": "2026-11-17", "end": "2026-12-16"}
    assert out["injected_anomalies"][0]["start"] == "2026-12-11"
    assert out["generator"]["seed"] == 5 + date(2026, 12, 17).toordinal()
    assert "days_before_end" in data["injected_anomalies"][0]  # the input is not modified


@pytest.mark.parametrize(
    "block", [{"rolling_days": 0, "end": "yesterday"}, {"rolling_days": 10, "end": "today"}]
)
def test_resolve_rejects_a_malformed_block(block):
    with pytest.raises(ValueError):
        resolve_rolling({"date_range": block}, date(2026, 12, 17))


def test_rolling_manifest_validates_with_today(manifest):
    assert _invoke("data", "generate", manifest, "--today", "2026-12-17").exit_code == 0
    result = _invoke("data", "validate", manifest, "--today", "2026-12-17")
    assert result.exit_code == 0, result.output
    assert "OK: demo_live" in result.output
    # The file was generated for another day, so its rows fall outside the resolved range.
    stale = _invoke("data", "validate", manifest, "--today", "2027-02-01")
    assert stale.exit_code == 1


def test_a_different_day_gives_a_different_file(manifest, tmp_path):
    csv_path = tmp_path / "raw" / "demo_live.csv"
    _invoke("data", "generate", manifest, "--today", "2026-12-17")
    first = csv_path.read_bytes()
    _invoke("data", "generate", manifest, "--today", "2026-12-18")
    assert csv_path.read_bytes() != first


def test_bad_today_is_a_usage_error(manifest):
    assert _invoke("data", "generate", manifest, "--today", "yesterday").exit_code == 2


def test_packaged_demo_manifest_matches_the_repo_copy():
    """The cloud job reads the copy inside the package; it must not drift from data/manifests."""
    from pathlib import Path

    import anometrics.demo_data as demo_data

    packaged = Path(demo_data.__file__).parent / "demo_live.yaml"
    assert packaged.read_bytes() == DEMO.read_bytes()

"""Each of the 9 anomaly types changes exactly the intended columns on exactly the intended days."""

from __future__ import annotations

from dataclasses import asdict
from datetime import date, timedelta
from typing import Any

import pytest

from anometrics.datagen.generator import GeneratedDataset, generate
from anometrics.datagen.injection import INJECTORS
from anometrics.datagen.labels import label_rows
from anometrics.datagen.profiles import GeneratorError

START = date(2026, 1, 1)
DAYS = 20
ANOMALY_START = date(2026, 1, 10)

PROFILE = {
    "base_impressions": 10000,
    "base_ctr": 0.05,
    "base_cpc": 10.0,
    "base_cvr": 0.1,
    "avg_order_value": 100,
    "daily_budget": 100000,
    "noise_cv": 0.05,
    "cpc_noise_sd": 0.05,
}
COLUMNS = ("impressions", "clicks", "cost", "conversions", "conversion_value")


def _manifest(anomalies: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "dataset_id": "tiny",
        "date_range": {"start": START, "end": START + timedelta(days=DAYS - 1)},
        "generator": {
            "seed": 3,
            "days": DAYS,
            "profiles": {"p": PROFILE},
            "accounts": [{"code": "A", "campaigns": [{"code": "C1", "profile": "p"}]}],
        },
        "injected_anomalies": anomalies,
    }


def _anomaly(kind: str, **extra: Any) -> dict[str, Any]:
    return {
        "id": "X1",
        "account": "A",
        "campaign": "C1",
        "type": kind,
        "start": ANOMALY_START,
        "expected_metrics": ["cost"],
        **extra,
    }


def _by_date(dataset: GeneratedDataset) -> dict[date, dict[str, Any]]:
    return {row.metric_date: asdict(row) for row in dataset.rows}


def _changed(kind: str, **extra: Any) -> tuple[dict[date, set[str]], dict[date, dict[str, Any]]]:
    """Columns that differ from a run without the anomaly (same seed), per day, and the new rows."""
    base = _by_date(generate(_manifest([])))
    new = _by_date(generate(_manifest([_anomaly(kind, **extra)])))
    changed = {
        day: {c for c in (*COLUMNS, "revealed") if new[day][c] != base[day][c]} for day in base
    }
    return {d: cols for d, cols in changed.items() if cols}, new


def _days(first: int, count: int) -> set[date]:
    return {ANOMALY_START + timedelta(days=first + i) for i in range(count)}


CASES = [
    # type, extra manifest fields, expected changed columns, affected days
    (
        "budget_spike",
        {"params": {"factor": 3.0}},
        {"impressions", "clicks", "cost", "conversions", "conversion_value", "revealed"},
        _days(0, 1),
    ),
    ("cpc_spike", {"params": {"factor": 2.0}}, {"cost"}, _days(0, 1)),
    ("traffic_junk", {"params": {"factor": 3.0}}, {"clicks"}, _days(0, 1)),
    (
        "ctr_drop",
        {"params": {"factor_impr": 2.0}, "duration_days": 2},
        {"impressions"},
        _days(0, 2),
    ),
    (
        "zero_out",
        {"duration_days": 3},
        {"conversions", "conversion_value", "revealed"},
        _days(0, 3),
    ),
    (
        "conv_drop",
        {"params": {"factor": 0.5}, "duration_days": 2},
        {"conversions", "conversion_value", "revealed"},
        _days(0, 2),
    ),
    (
        "delivery_stop",
        {"params": {"factor": 0.05}},
        {"impressions", "clicks", "cost", "conversions", "conversion_value", "revealed"},
        _days(0, 1),
    ),
    (
        "level_shift",
        {"params": {"factor": 2.0}},
        {"impressions", "clicks", "cost", "conversions", "conversion_value", "revealed"},
        _days(0, (START + timedelta(days=DAYS - 1) - ANOMALY_START).days + 1),
    ),
    ("gradual_drift", {"params": {"pct_total": 50}, "duration_days": 4}, {"cost"}, _days(0, 4)),
]


def test_every_type_has_an_injector_and_a_case() -> None:
    assert {case[0] for case in CASES} == set(INJECTORS) and len(INJECTORS) == 9


@pytest.mark.parametrize(("kind", "extra", "columns", "days"), CASES, ids=[c[0] for c in CASES])
def test_changes_only_intended_columns_on_intended_days(
    kind: str, extra: dict[str, Any], columns: set[str], days: set[date]
) -> None:
    changed, _ = _changed(kind, **extra)
    assert set(changed) <= days, f"{kind} touched days outside {sorted(days)}"
    for day, cols in changed.items():
        assert cols <= columns, f"{kind} on {day} changed unexpected {cols - columns}"
    # Every intended column really moves on at least one affected day.
    assert set().union(*changed.values()) >= columns - {
        "conversions",
        "conversion_value",
        "revealed",
    }


def test_budget_spike_scales_volume_and_cost() -> None:
    base = _by_date(generate(_manifest([])))[ANOMALY_START]
    _, new = _changed("budget_spike", params={"factor": 3.0})
    row = new[ANOMALY_START]
    assert row["cost"] == pytest.approx(base["cost"] * 3)
    assert row["clicks"] == pytest.approx(base["clicks"] * 3, abs=1)
    assert row["impressions"] == pytest.approx(base["impressions"] * 3, abs=1)


def test_cpc_spike_keeps_clicks_and_doubles_cost() -> None:
    base = _by_date(generate(_manifest([])))[ANOMALY_START]
    _, new = _changed("cpc_spike", params={"factor": 2.0})
    assert new[ANOMALY_START]["clicks"] == base["clicks"]
    assert new[ANOMALY_START]["cost"] == pytest.approx(base["cost"] * 2)


def test_zero_out_keeps_clicks_and_zeroes_every_snapshot() -> None:
    _, new = _changed("zero_out", duration_days=3)
    for day in _days(0, 3):
        assert new[day]["conversions"] == 0 and new[day]["conversion_value"] == 0
        assert new[day]["revealed"] == (0.0, 0.0, 0.0, 0.0)
        assert new[day]["clicks"] > 100


def test_level_shift_lasts_until_the_end() -> None:
    changed, _ = _changed("level_shift", params={"factor": 2.0})
    assert max(changed) == START + timedelta(days=DAYS - 1)


def test_gradual_drift_rises_linearly_to_pct_total() -> None:
    base = _by_date(generate(_manifest([])))
    _, new = _changed("gradual_drift", params={"pct_total": 50}, duration_days=4)
    for step in range(4):
        day = ANOMALY_START + timedelta(days=step)
        assert new[day]["cost"] == pytest.approx(base[day]["cost"] * (1 + 0.5 * (step + 1) / 4))


def test_clicks_never_exceed_impressions_after_injection() -> None:
    _, new = _changed("traffic_junk", params={"factor": 10_000})
    assert all(row["clicks"] <= row["impressions"] for row in new.values())


def test_missing_param_is_a_clear_error() -> None:
    with pytest.raises(GeneratorError, match="factor"):
        generate(_manifest([_anomaly("budget_spike")]))
    with pytest.raises(GeneratorError, match="factor_impr"):
        generate(_manifest([_anomaly("ctr_drop", params={"factor": 2})]))


def test_unknown_type_and_bad_targets_are_rejected() -> None:
    with pytest.raises(GeneratorError, match="unknown type"):
        generate(_manifest([_anomaly("meteor_strike")]))
    with pytest.raises(GeneratorError, match="not in generator.accounts"):
        generate(_manifest([_anomaly("zero_out", campaign="C9")]))
    with pytest.raises(GeneratorError, match="outside"):
        generate(_manifest([_anomaly("zero_out", start=date(2027, 1, 1))]))


def test_label_rows_cover_each_expected_metric_and_the_affected_span() -> None:
    anomalies = [
        _anomaly("zero_out", duration_days=3, expected_metrics=["conversions", "cvr"]),
        {**_anomaly("level_shift", params={"factor": 2}), "id": "X2"},
    ]
    last = START + timedelta(days=DAYS - 1)
    rows = label_rows(anomalies, last)
    assert [(r["anomaly_id"], r["metric"]) for r in rows] == [
        ("X1", "conversions"),
        ("X1", "cvr"),
        ("X2", "cost"),
    ]
    assert rows[0]["start_date"] == "2026-01-10" and rows[0]["end_date"] == "2026-01-12"
    assert rows[2]["end_date"] == last.isoformat()
    assert rows[0]["expected_severity"] == ""

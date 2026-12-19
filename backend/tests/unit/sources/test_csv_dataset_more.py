"""Extra CSV source tests: warnings, money units, optional columns, replay columns."""

from __future__ import annotations

import warnings
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from anometrics.sources.csv_dataset import CsvDatasetSource
from tests.helpers.datasets import DELETE, daily_rows, write_dataset

START = date(2026, 1, 1)


def _all_rows(source: CsvDatasetSource) -> list:
    account = source.list_accounts()[0]
    return list(source.fetch_daily_metrics(account, date.min, date.max))


def test_extra_columns_warn_but_load(tmp_path: Path) -> None:
    rows = daily_rows("ACC1", "C1", START, 5)
    for row in rows:
        row["mystery"] = "x"
    path = write_dataset(tmp_path, rows, extra_columns=["mystery"])
    with pytest.warns(UserWarning, match="mystery"):
        source = CsvDatasetSource(path)
    assert len(_all_rows(source)) == 5


def test_no_warning_without_extra_columns(tmp_path: Path) -> None:
    path = write_dataset(tmp_path, daily_rows("ACC1", "C1", START, 5))
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        CsvDatasetSource(path)


def test_money_unit_micros_is_used_as_is(tmp_path: Path) -> None:
    rows = daily_rows("ACC1", "C1", START, 3, spend=3_880_000_000, revenue=21_600_000_000)
    path = write_dataset(
        tmp_path,
        rows,
        manifest_overrides={"money_unit": "micros"},
    )
    first = _all_rows(CsvDatasetSource(path))[0]
    assert first.cost_micros == 3_880_000_000
    assert first.conversion_value_micros == 21_600_000_000


def test_missing_optional_columns_become_zero(tmp_path: Path) -> None:
    path = write_dataset(
        tmp_path,
        daily_rows("ACC1", "C1", START, 3),
        manifest_overrides={"column_map": {"conversions": DELETE, "conversion_value": DELETE}},
    )
    for row in _all_rows(CsvDatasetSource(path)):
        assert row.conversions == Decimal("0.0000")
        assert row.conversion_value_micros == 0


def test_campaign_name_and_defaults(tmp_path: Path) -> None:
    rows = daily_rows("ACC1", "C1", START, 3, name="Old name") + daily_rows(
        "ACC1", "C1", date(2026, 1, 4), 2, name="New name", status="PAUSED"
    )
    path = write_dataset(tmp_path, rows)
    source = CsvDatasetSource(path)
    campaign = source.list_campaigns(source.list_accounts()[0])[0]
    assert (campaign.name, campaign.status) == ("New name", "PAUSED")

    bare = write_dataset(
        tmp_path / "bare",
        daily_rows("ACC1", "C1", START, 3),
        manifest_overrides={"column_map": {"campaign_name": DELETE, "campaign_status": DELETE}},
    )
    source = CsvDatasetSource(bare)
    campaign = source.list_campaigns(source.list_accounts()[0])[0]
    assert (campaign.name, campaign.status) == ("C1", "ENABLED")


def test_account_overrides_from_manifest(tmp_path: Path) -> None:
    rows = daily_rows("ACC1", "C1", START, 3) + daily_rows("ACC2", "D1", START, 3)
    path = write_dataset(
        tmp_path,
        rows,
        manifest_overrides={
            "accounts": [{"code": "ACC2", "name": "Shop Two", "currency": "USD", "timezone": "UTC"}]
        },
    )
    accounts = {a.external_id: a for a in CsvDatasetSource(path).list_accounts()}
    assert accounts["ACC1"].name == "ACC1" and accounts["ACC1"].currency_code == "INR"
    assert accounts["ACC2"].name == "Shop Two"
    assert (accounts["ACC2"].currency_code, accounts["ACC2"].time_zone) == ("USD", "UTC")


def test_fetch_window_and_account_filter(tmp_path: Path) -> None:
    rows = daily_rows("ACC1", "C1", START, 10) + daily_rows("ACC2", "D1", START, 10)
    source = CsvDatasetSource(write_dataset(tmp_path, rows))
    acc1 = source.list_accounts()[0]
    fetched = list(source.fetch_daily_metrics(acc1, date(2026, 1, 3), date(2026, 1, 5)))
    assert [r.metric_date.day for r in fetched] == [3, 4, 5]
    assert {r.account_external_id for r in fetched} == {"ACC1"}


def test_earliest_date_none_when_everything_hidden(tmp_path: Path) -> None:
    path = write_dataset(tmp_path, daily_rows("ACC1", "C1", START, 5))
    source = CsvDatasetSource(path, as_of=START)
    account = source.list_accounts()[0]
    assert source.earliest_date(account) is None
    assert source.list_campaigns(account) == []


def test_conversions_quantised_to_four_places(tmp_path: Path) -> None:
    rows = daily_rows("ACC1", "C1", START, 1, overrides={START: {"conv": "1.23456"}})
    row = _all_rows(CsvDatasetSource(write_dataset(tmp_path, rows)))[0]
    assert row.conversions == Decimal("1.2346")


def test_revealed_conversion_columns_follow_as_of(tmp_path: Path) -> None:
    extras = ["conv_revealed_d0", "conv_revealed_d1", "conv_revealed_d2", "conv_revealed_d3"]
    rows = daily_rows("ACC1", "C1", START, 6)
    for row in rows:
        row.update(
            {
                "conv_revealed_d0": 1,
                "conv_revealed_d1": 2,
                "conv_revealed_d2": 3,
                "conv_revealed_d3": 4,
            }
        )
    path = write_dataset(tmp_path, rows, extra_columns=extras)
    with warnings.catch_warnings():
        warnings.simplefilter("error")  # revealed columns are expected, not "extra"
        source = CsvDatasetSource(path, as_of=date(2026, 1, 6))
    by_day = {r.metric_date.day: r.conversions for r in _all_rows(source)}
    # as_of = Jan 6: Jan 5 -> d0, Jan 4 -> d1, Jan 3 -> d2, Jan 2 and Jan 1 -> d3
    assert by_day == {5: Decimal(1), 4: Decimal(2), 3: Decimal(3), 2: Decimal(4), 1: Decimal(4)}
    # without as_of the main conversions column is used
    plain = {r.metric_date.day: r.conversions for r in _all_rows(CsvDatasetSource(path))}
    assert plain[1] == Decimal("12.0000")

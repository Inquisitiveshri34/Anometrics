"""No money field in the API carries float noise (#14)."""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from typing import Any

import pytest

from tests.helpers.mini import quick_seed

pytestmark = pytest.mark.integration

Sql = Callable[..., list[dict[str, Any]]]


def _decimals(number: float) -> int:
    exponent = Decimal(repr(number)).as_tuple().exponent
    assert isinstance(exponent, int)
    return -exponent if exponent < 0 else 0


def _seed_two_days(cli: Any, tmp_path: Any, sql: Sql) -> str:
    """ACC1 with one campaign spending 84,070.05 on 9 Feb and 65,438.59 on 10 Feb (INR)."""
    quick_seed(cli, tmp_path)
    sql("DELETE FROM daily_metrics")
    campaign = sql(
        "SELECT c.id FROM campaigns c JOIN accounts a ON a.id = c.account_id "
        "WHERE a.external_id = 'ACC1' AND c.external_id = 'C1'"
    )[0]["id"]
    for day, micros in (("2026-02-09", 84_070_050_000), ("2026-02-10", 65_438_590_000)):
        sql(
            "INSERT INTO daily_metrics (campaign_id, metric_date, impressions, clicks, "
            "cost_micros, conversions, conversion_value_micros) "
            "VALUES (:c, :d, 10000, 400, :m, 7, 0)",
            c=campaign,
            d=day,
            m=micros,
        )
    return str(sql("SELECT id FROM accounts WHERE external_id = 'ACC1'")[0]["id"])


def test_kpi_change_abs_is_rounded_to_the_minor_unit(
    tmp_path: Any, cli: Any, api: Any, sql: Sql
) -> None:
    account_id = _seed_two_days(cli, tmp_path, sql)
    response = api.get(
        f"/accounts/{account_id}/kpis", params={"from": "2026-02-10", "to": "2026-02-10"}
    )
    assert "18631.460000000006" not in response.text
    kpis = {k["key"]: k for k in response.json()["kpis"]}
    assert kpis["cost"]["change_abs"] == -18631.46
    assert kpis["cost"]["value"] == 65438.59 and kpis["cost"]["previous"] == 84070.05
    for key in ("cost", "cpa"):
        for field in ("value", "previous", "change_abs"):
            assert _decimals(kpis[key][field]) <= 2, (key, field, kpis[key][field])


def test_campaign_table_money_is_rounded(tmp_path: Any, cli: Any, api: Any, sql: Sql) -> None:
    account_id = _seed_two_days(cli, tmp_path, sql)
    items = api.get(
        f"/accounts/{account_id}/campaigns", params={"from": "2026-02-10", "to": "2026-02-10"}
    ).json()["items"]
    row = next(item for item in items if item["cost"] > 0)
    assert row["cost"] == 65438.59
    assert row["cpa"] == 9348.37  # 65438.59 / 7 = 9348.37 (rounded, not 9348.368571428571)
    assert _decimals(row["cpa"]) <= 2


@pytest.mark.parametrize("metric", ["cost", "cpc", "cpa"])
def test_series_money_values_and_band_are_rounded(
    tmp_path: Any, cli: Any, api: Any, sql: Sql, metric: str
) -> None:
    quick_seed(cli, tmp_path)
    campaign = sql("SELECT id FROM campaigns WHERE external_id = 'C1'")[0]["id"]
    body = api.get(
        f"/campaigns/{campaign}/series",
        params={"metric": metric, "from": "2026-01-01", "to": "2026-02-14"},
    ).json()
    assert body["unit"] == "currency"
    numbers = [
        point[field]
        for point in body["points"]
        for field in ("value", "baseline", "band_low", "band_high")
        if point[field] is not None
    ]
    assert numbers, "the series should have values"
    assert all(_decimals(number) <= 2 for number in numbers)


def test_alert_evidence_money_is_rounded(tmp_path: Any, cli: Any, api: Any) -> None:
    quick_seed(cli, tmp_path)
    alerts = api.get("/alerts", params={"page_size": 100}).json()["items"]
    money = 0
    for alert in alerts:
        for anomaly in api.get(f"/alerts/{alert['id']}").json()["anomalies"]:
            if anomaly["metric"] in ("cost", "cpc", "cpa"):
                money += 1
                for field in ("observed", "baseline", "spread", "spread_effective"):
                    assert _decimals(anomaly[field]) <= 2, (anomaly["metric"], field)
    assert money > 0, "the seeded alerts should include a money metric"

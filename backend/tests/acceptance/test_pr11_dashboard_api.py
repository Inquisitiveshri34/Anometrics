"""PR-11 acceptance tests: accounts, KPIs, campaigns, series, errors, formatting."""
from __future__ import annotations

from datetime import date

import pytest

from tests.helpers.mini import quick_seed

pytestmark = pytest.mark.integration


@pytest.fixture
def seeded(tmp_path, cli, api):
    quick_seed(cli, tmp_path)
    return api


def _account(api, name):
    items = api.get("/accounts").json()["items"]
    return next(a for a in items if a["name"] == name)


def _campaign_id(sql, external_id):
    return str(sql("SELECT id FROM campaigns WHERE external_id = :e", e=external_id)[0]["id"])


def test_accounts_list(seeded):
    body = seeded.get("/accounts").json()
    assert body["total"] == 2 and body["page"] == 1
    names = sorted(a["name"] for a in body["items"])
    assert names == ["Client B Fitness", "Décor Store"]
    decor = _account(seeded, "Décor Store")
    assert decor["currency_code"] == "INR" and decor["time_zone"] == "Asia/Kolkata"
    assert decor["last_data_date"] == "2026-02-14"
    assert set(decor["open_alerts"]) == {"critical", "warning", "info"}
    assert decor["open_alerts"]["critical"] >= 2


def test_unknown_account_is_problem_404(seeded):
    response = seeded.get("/accounts/00000000-0000-0000-0000-000000000000")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["code"] == "NOT_FOUND" and body["status"] == 404 and body["request_id"]


def test_malformed_id_is_validation_problem(seeded):
    response = seeded.get("/accounts/not-a-uuid")
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "VALIDATION_FAILED" and isinstance(body["errors"], list) and body["errors"]


def test_kpis_match_sql_and_compare_previous_period(seeded, sql):
    account = _account(seeded, "Décor Store")
    body = seeded.get(f"/accounts/{account['id']}/kpis", params={"from": "2026-02-08", "to": "2026-02-14"}).json()
    assert body["previous_period"] == {"from": "2026-02-01", "to": "2026-02-07"}
    kpis = {k["key"]: k for k in body["kpis"]}
    assert list(kpis)[:4] == ["cost", "clicks", "conversions", "cpa"]

    def sums(start, end):
        return sql(
            "SELECT sum(cost) AS cost, sum(clicks) AS clicks, sum(conversions) AS conv FROM v_campaign_daily v "
            "JOIN accounts a ON a.id = v.account_id WHERE a.name='Décor Store' AND metric_date BETWEEN :s AND :e",
            s=start, e=end,
        )[0]

    cur, prev = sums("2026-02-08", "2026-02-14"), sums("2026-02-01", "2026-02-07")
    assert kpis["cost"]["value"] == pytest.approx(float(cur["cost"]), rel=1e-6)
    assert kpis["clicks"]["value"] == pytest.approx(float(cur["clicks"]))
    assert kpis["cpa"]["value"] == pytest.approx(float(cur["cost"]) / float(cur["conv"]), abs=0.005)
    assert kpis["cost"]["previous"] == pytest.approx(float(prev["cost"]), rel=1e-6)
    expected_change = (float(cur["cost"]) - float(prev["cost"])) / float(prev["cost"])
    assert kpis["cost"]["change_pct"] == pytest.approx(expected_change, rel=1e-6)
    assert kpis["cost"]["value_display"].startswith("₹")
    assert kpis["cpa"]["is_good"] is (kpis["cpa"]["change_pct"] <= 0)


def test_kpis_without_conversions_show_dash(seeded):
    account = _account(seeded, "Décor Store")
    body = seeded.get(f"/accounts/{account['id']}/kpis", params={"from": "2025-01-01", "to": "2025-01-07"}).json()
    cpa = next(k for k in body["kpis"] if k["key"] == "cpa")
    assert cpa["value"] is None and cpa["value_display"] == "—"


def test_campaign_table(seeded):
    account = _account(seeded, "Décor Store")
    items = seeded.get(f"/accounts/{account['id']}/campaigns",
                       params={"from": "2026-02-08", "to": "2026-02-14"}).json()["items"]
    assert sorted(c["name"] for c in items) == ["Campaign X", "Search - Brand", "Search - Generic"]
    assert {"id", "name", "status", "cost", "cost_display", "clicks", "conversions", "cpa",
            "cpa_display", "open_alerts", "muted_until"} <= set(items[0])


def test_series_with_baseline_band_and_anomaly_marker(seeded, sql):
    campaign = _campaign_id(sql, "C1")
    body = seeded.get(f"/campaigns/{campaign}/series",
                      params={"metric": "cost", "from": "2026-01-01", "to": "2026-02-14"}).json()
    assert body["metric"] == "cost" and body["currency_code"] == "INR"
    points = {p["date"]: p for p in body["points"]}
    assert len(points) == 45
    assert points["2026-01-02"]["baseline"] is None
    normal = points["2026-01-20"]
    assert normal["baseline"] is not None
    assert normal["band_low"] < normal["baseline"] < normal["band_high"]
    assert normal["anomaly"] is None
    spike = points["2026-01-25"]
    assert spike["anomaly"]["severity"] == "critical"
    assert spike["anomaly"]["direction"] == "spike"
    assert spike["anomaly"]["alert_id"]
    assert spike["value"] > spike["band_high"]


def test_series_rejects_unknown_metric_and_long_ranges(seeded, sql):
    campaign = _campaign_id(sql, "C1")
    assert seeded.get(f"/campaigns/{campaign}/series", params={"metric": "revenue"}).status_code == 422
    too_long = seeded.get(f"/campaigns/{campaign}/series",
                          params={"metric": "cost", "from": "2024-01-01", "to": "2026-02-14"})
    assert too_long.status_code == 422


@pytest.mark.parametrize(("value", "currency", "expected"), [
    (12_400, "INR", "₹12,400"),
    (124_000, "INR", "₹1,24,000"),
    (42.5, "INR", "₹42.50"),
    (3_880, "USD", "$3,880"),
])
def test_format_money(value, currency, expected):
    from anometrics.core.formatting import format_money

    assert format_money(value, currency) == expected


def test_other_formatters():
    from anometrics.core.formatting import (
        format_change_pct, format_count, format_date, format_percent,
    )

    assert format_count(2950) == "2,950"
    assert format_percent(0.041) == "4.1%"
    assert format_percent(0.0035) == "0.35%"
    assert format_date(date(2026, 12, 16)) == "16 Dec 2026"
    assert format_change_pct(0.5186) == "+51.9%"
    assert format_change_pct(-0.2738) == "\u221227.4%"   # true minus sign

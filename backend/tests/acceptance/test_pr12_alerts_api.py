"""PR-12 acceptance tests: alert list (filters, sort, paging), alert detail, OpenAPI contract."""
from __future__ import annotations

import json

import pytest

from tests.helpers.db import REPO_ROOT
from tests.helpers.mini import quick_seed

SEVERITY_ORDER = {"critical": 0, "warning": 1, "info": 2}


@pytest.fixture
def seeded(tmp_path, cli, api):
    quick_seed(cli, tmp_path)
    return api


def _alert_id(sql, campaign, day):
    return str(sql(
        "SELECT a.id FROM alerts a JOIN campaigns c ON c.id = a.campaign_id "
        "WHERE c.external_id = :c AND a.metric_date = :d", c=campaign, d=day,
    )[0]["id"])


@pytest.mark.integration
def test_list_defaults_newest_first_without_retracted(seeded, sql):
    sql("UPDATE alerts SET status = 'retracted' WHERE id = (SELECT id FROM alerts ORDER BY metric_date LIMIT 1)")
    body = seeded.get("/alerts").json()
    items = body["items"]
    assert body["total"] == len(items) and items
    dates = [i["metric_date"] for i in items]
    assert dates == sorted(dates, reverse=True)
    assert all(i["status"] != "retracted" for i in items)
    assert {"id", "account", "campaign", "metric_date", "severity", "status", "headline",
            "anomaly_count", "is_muted", "created_at"} <= set(items[0])


@pytest.mark.integration
def test_pagination(seeded):
    total = seeded.get("/alerts").json()["total"]
    first = seeded.get("/alerts", params={"page": 1, "page_size": 1}).json()
    second = seeded.get("/alerts", params={"page": 2, "page_size": 1}).json()
    assert first["total"] == total and len(first["items"]) == 1
    assert first["items"][0]["id"] != second["items"][0]["id"]
    assert seeded.get("/alerts", params={"page_size": 101}).status_code == 422


@pytest.mark.integration
def test_filter_by_severity_and_status(seeded):
    items = seeded.get("/alerts", params=[("severity", "critical"), ("status", "open")]).json()["items"]
    assert items and all(i["severity"] == "critical" and i["status"] == "open" for i in items)


@pytest.mark.integration
def test_sort_by_severity(seeded):
    items = seeded.get("/alerts", params={"sort": "severity"}).json()["items"]
    ranks = [SEVERITY_ORDER[i["severity"]] for i in items]
    assert ranks == sorted(ranks)


@pytest.mark.integration
def test_filter_by_account(seeded, sql):
    acc2 = str(sql("SELECT id FROM accounts WHERE external_id='ACC2'")[0]["id"])
    items = seeded.get("/alerts", params={"account_id": acc2}).json()["items"]
    assert items and all(i["account"]["id"] == acc2 for i in items)


@pytest.mark.integration
def test_filter_by_metric(seeded, sql):
    items = seeded.get("/alerts", params={"metric": "conversions"}).json()["items"]
    assert _alert_id(sql, "C2", "2026-01-30") in {i["id"] for i in items}


@pytest.mark.integration
def test_alert_detail(seeded, sql):
    alert_id = _alert_id(sql, "C1", "2026-01-25")
    body = seeded.get(f"/alerts/{alert_id}").json()
    assert body["severity"] == "critical" and body["what_to_check"]
    cost = next(a for a in body["anomalies"] if a["metric"] == "cost")
    assert {"metric", "direction", "rule", "method", "observed", "observed_display", "baseline",
            "baseline_display", "spread", "spread_effective", "z_score", "ratio", "threshold",
            "window_start", "window_end", "baseline_days", "severity", "status"} <= set(cost)
    assert cost["observed_display"].startswith("₹") and cost["baseline_days"] == 14
    assert any(e["type"] == "created" for e in body["events"])
    assert body["notifications"] == []


@pytest.mark.integration
def test_unknown_alert_is_404(seeded):
    assert seeded.get("/alerts/00000000-0000-0000-0000-000000000000").status_code == 404


def test_openapi_snapshot_matches_committed_contract():
    from anometrics.core.config import get_settings
    from anometrics.main import create_app

    get_settings.cache_clear()
    generated = create_app().openapi()
    committed = json.loads((REPO_ROOT / "openapi" / "openapi.json").read_text(encoding="utf-8"))
    assert generated == committed, "run `make api-client` and commit openapi/openapi.json"

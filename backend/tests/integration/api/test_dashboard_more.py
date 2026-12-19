"""PR-11 extra tests: pagination limits, default KPI range, is_good, status filter, 404s, CORS."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from anometrics.api.deps import get_clock
from anometrics.core.clock import FixedClock
from anometrics.services.dashboard import _KPI_SPECS, _kpi
from tests.helpers.mini import quick_seed

pytestmark = pytest.mark.integration


@pytest.fixture
def seeded(tmp_path, cli, api):
    quick_seed(cli, tmp_path)
    return api


def _decor(api):
    items = api.get("/accounts").json()["items"]
    return next(a for a in items if a["name"] == "Décor Store")


def test_pagination_limits(seeded):
    assert seeded.get("/accounts", params={"page_size": 101}).status_code == 422
    assert seeded.get("/accounts", params={"page_size": 0}).status_code == 422
    assert seeded.get("/accounts", params={"page": 0}).status_code == 422
    body = seeded.get("/accounts", params={"page_size": 1, "page": 2}).json()
    assert body["page"] == 2 and body["page_size"] == 1 and body["total"] == 2
    assert len(body["items"]) == 1


def test_default_kpi_range_is_last_seven_complete_days_in_account_time_zone(seeded):
    account = _decor(seeded)
    # 2026-02-15 20:00 UTC is already 2026-02-16 01:30 in Asia/Kolkata -> last complete day is 15th.
    seeded.client.app.dependency_overrides[get_clock] = lambda: FixedClock(
        datetime(2026, 2, 15, 20, 0, tzinfo=UTC)
    )
    body = seeded.get(f"/accounts/{account['id']}/kpis").json()
    assert body["period"] == {"from": "2026-02-09", "to": "2026-02-15"}
    assert body["previous_period"] == {"from": "2026-02-02", "to": "2026-02-08"}
    assert [k["key"] for k in body["kpis"]] == ["cost", "clicks", "conversions", "cpa", "ctr"]

    seeded.client.app.dependency_overrides[get_clock] = lambda: FixedClock(
        datetime(2026, 2, 15, 6, 0, tzinfo=UTC)
    )
    body = seeded.get(f"/accounts/{account['id']}/kpis").json()
    assert body["period"] == {"from": "2026-02-08", "to": "2026-02-14"}


@pytest.mark.parametrize("spec", _KPI_SPECS, ids=lambda s: s.key)
def test_is_good_follows_the_metric_direction(spec):
    up = _kpi(spec, 120.0, 100.0, "INR")
    down = _kpi(spec, 80.0, 100.0, "INR")
    flat = _kpi(spec, 100.0, 100.0, "INR")
    assert (up.direction, down.direction, flat.direction) == ("up", "down", "flat")
    assert up.is_good is spec.higher_is_better
    assert down.is_good is (not spec.higher_is_better)
    assert flat.is_good is True
    assert up.change_pct == pytest.approx(0.2)


def test_kpi_with_zero_previous_has_no_percentage():
    spec = _KPI_SPECS[0]
    kpi = _kpi(spec, 50.0, 0.0, "INR")
    assert kpi.change_pct is None and kpi.change_display == "—" and kpi.change_abs == 50.0
    unknown = _kpi(spec, None, 10.0, "INR")
    assert unknown.value_display == "—" and unknown.direction == "flat" and unknown.is_good


def test_campaign_status_filter(seeded, sql):
    account = _decor(seeded)
    sql("UPDATE campaigns SET status = 'PAUSED' WHERE name = 'Campaign X'")
    params = {"from": "2026-02-08", "to": "2026-02-14"}
    paused = seeded.get(
        f"/accounts/{account['id']}/campaigns", params={**params, "status": "PAUSED"}
    )
    assert [c["name"] for c in paused.json()["items"]] == ["Campaign X"]
    assert paused.json()["total"] == 1
    enabled = seeded.get(
        f"/accounts/{account['id']}/campaigns", params={**params, "status": "ENABLED"}
    )
    assert "Campaign X" not in [c["name"] for c in enabled.json()["items"]]
    assert (
        seeded.get(f"/accounts/{account['id']}/campaigns", params={"status": "BOGUS"}).status_code
        == 422
    )


def test_campaign_table_totals_match_kpis(seeded):
    account = _decor(seeded)
    params = {"from": "2026-02-08", "to": "2026-02-14"}
    kpis = {
        k["key"]: k
        for k in seeded.get(f"/accounts/{account['id']}/kpis", params=params).json()["kpis"]
    }
    items = seeded.get(f"/accounts/{account['id']}/campaigns", params=params).json()["items"]
    assert sum(c["cost"] for c in items) == pytest.approx(kpis["cost"]["value"], rel=1e-6)
    assert sum(c["clicks"] for c in items) == kpis["clicks"]["value"]
    assert all(set(c["open_alerts"]) == {"critical", "warning", "info"} for c in items)


def test_invalid_ranges_are_validation_problems(seeded, sql):
    account = _decor(seeded)
    reversed_range = seeded.get(
        f"/accounts/{account['id']}/kpis", params={"from": "2026-02-14", "to": "2026-02-08"}
    )
    assert (
        reversed_range.status_code == 422 and reversed_range.json()["code"] == "VALIDATION_FAILED"
    )
    bad_date = seeded.get(f"/accounts/{account['id']}/kpis", params={"from": "yesterday"})
    assert bad_date.status_code == 422 and bad_date.json()["errors"][0]["field"] == "from"


def test_unknown_campaign_and_series_are_404(seeded):
    missing = "00000000-0000-0000-0000-000000000000"
    for path in (f"/campaigns/{missing}", f"/campaigns/{missing}/series?metric=cost"):
        response = seeded.get(path)
        assert response.status_code == 404 and response.json()["code"] == "NOT_FOUND"
    assert seeded.get("/campaigns/nope/series?metric=cost").status_code == 422


def test_campaign_detail_and_default_series(seeded, sql):
    campaign = str(sql("SELECT id FROM campaigns WHERE external_id = 'C1'")[0]["id"])
    detail = seeded.get(f"/campaigns/{campaign}").json()
    assert detail["id"] == campaign and detail["currency_code"] == "INR"
    series = seeded.get(f"/campaigns/{campaign}/series", params={"metric": "ctr"}).json()
    assert series["unit"] == "ratio" and series["settings"]["method"] in {"zscore", "mad"}


def test_unknown_route_is_problem_json(seeded):
    response = seeded.get("/nothing-here")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["code"] == "NOT_FOUND"


def test_cors_allows_the_app_origin_only(seeded):
    ok = seeded.get("/accounts", headers={"Origin": "http://localhost:4200"})
    assert ok.headers["access-control-allow-origin"] == "http://localhost:4200"
    other = seeded.get("/accounts", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in other.headers


def test_scope_dependency_refuses_cloud(monkeypatch):
    from anometrics.api.deps import ensure_scope_is_safe
    from anometrics.core.config import Settings

    with pytest.raises(RuntimeError, match="PR-17"):
        ensure_scope_is_safe(Settings(anometrics_env="cloud"))
    ensure_scope_is_safe(Settings(anometrics_env="ci"))

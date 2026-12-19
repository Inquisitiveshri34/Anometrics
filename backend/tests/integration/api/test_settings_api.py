"""Settings API beyond the locked acceptance tests: scope, strictness, paging, no-op saves."""

from __future__ import annotations

import uuid

import pytest

from tests.helpers.mini import prepare_mini

pytestmark = pytest.mark.integration

BODY = {
    "method": "zscore", "window_days": 14, "threshold": 3.0, "min_history_days": 7,
    "lookback_days": 3, "conversion_lag_days": 2,
    "min_volume": {"impressions_for_ctr": 500, "clicks_for_cpc": 20, "clicks_for_cvr": 30,
                   "conversions": 2, "cost": 1.0},
    "zero_conversion": {"min_baseline": 3, "min_click_share": 0.5},
    "channels": {"in_app": True, "email": True, "email_min_severity": "warning",
                 "email_recipients": []},
}  # fmt: skip


@pytest.fixture
def account_id(tmp_path, cli, api, sql) -> str:
    cli("pipeline", "--source", "dataset", "--manifest", prepare_mini(tmp_path),
        "--as-of", "2026-01-02")  # fmt: skip
    api.get("/accounts")
    return str(sql("SELECT id FROM accounts WHERE external_id='ACC1'")[0]["id"])


def test_unknown_or_out_of_scope_account_is_404_everywhere(api):
    other = uuid.uuid4()
    assert api.get(f"/accounts/{other}/settings").status_code == 404
    assert api.put(f"/accounts/{other}/settings", json=BODY).status_code == 404
    assert api.get(f"/accounts/{other}/settings/history").status_code == 404


def test_unknown_extra_field_is_rejected(api, account_id):
    response = api.put(f"/accounts/{account_id}/settings", json={**BODY, "colour": "red"})
    assert response.status_code == 422
    assert any(e["field"] == "colour" for e in response.json()["errors"])


def test_missing_field_is_rejected(api, account_id):
    body = {k: v for k, v in BODY.items() if k != "lookback_days"}
    assert api.put(f"/accounts/{account_id}/settings", json=body).status_code == 422


def test_nested_error_paths(api, account_id):
    body = {**BODY, "min_volume": {**BODY["min_volume"], "clicks_for_cvr": -1}}
    response = api.put(f"/accounts/{account_id}/settings", json=body)
    assert response.status_code == 422
    assert "min_volume.clicks_for_cvr" in {e["field"] for e in response.json()["errors"]}


def test_saving_unchanged_values_writes_no_history(api, account_id):
    assert api.put(f"/accounts/{account_id}/settings", json=BODY).status_code == 200
    page = api.get(f"/accounts/{account_id}/settings/history").json()
    assert page["total"] == 0 and page["items"] == []


def test_history_is_paginated_newest_first(api, account_id):
    for window in (21, 28, 35):
        body = {**BODY, "window_days": window}
        assert api.put(f"/accounts/{account_id}/settings", json=body).status_code == 200
    first = api.get(f"/accounts/{account_id}/settings/history?page=1&page_size=2").json()
    second = api.get(f"/accounts/{account_id}/settings/history?page=2&page_size=2").json()
    assert first["total"] == 3 and len(first["items"]) == 2 and len(second["items"]) == 1
    assert [i["new_value"] for i in first["items"]] == [35, 28]
    assert second["items"][0]["old_value"] == 14 and second["items"][0]["new_value"] == 21


def test_cost_minimum_is_stored_as_micros_in_history(api, account_id):
    body = {**BODY, "min_volume": {**BODY["min_volume"], "cost": 2.5}}
    assert api.put(f"/accounts/{account_id}/settings", json=body).status_code == 200
    item = api.get(f"/accounts/{account_id}/settings/history").json()["items"][0]
    assert (item["field"], item["old_value"], item["new_value"]) == (
        "min_cost_micros", 1000000, 2500000)  # fmt: skip
    assert api.get(f"/accounts/{account_id}/settings").json()["min_volume"]["cost"] == 2.5


def test_recipients_use_real_email_validation(api, account_id):
    url = f"/accounts/{account_id}/settings"
    bad = {
        **BODY,
        "channels": {**BODY["channels"], "email_recipients": ["meera@example.com", "meera@"]},
    }
    response = api.put(url, json=bad)
    assert response.status_code == 422
    assert [e["field"] for e in response.json()["errors"]] == ["channels.email_recipients.1"]

    good = {
        **BODY,
        "channels": {**BODY["channels"], "email_recipients": ["meera.k+alerts@example.com"]},
    }
    assert api.put(url, json=good).status_code == 200
    assert api.get(url).json()["channels"]["email_recipients"] == ["meera.k+alerts@example.com"]

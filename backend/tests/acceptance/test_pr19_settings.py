"""PR-19 acceptance tests: settings API, validation, history, effect on detection and in-app channel."""
from __future__ import annotations

import pytest

from tests.helpers.mini import prepare_mini

pytestmark = pytest.mark.integration

DEFAULTS = {
    "method": "zscore", "window_days": 14, "threshold": 3.5, "min_history_days": 7,
    "lookback_days": 3, "conversion_lag_days": 2,
    "min_volume": {"impressions_for_ctr": 500, "clicks_for_cpc": 20, "clicks_for_cvr": 30,
                   "conversions": 2, "cost": 1.0},
    "zero_conversion": {"min_baseline": 3, "min_click_share": 0.5},
    "channels": {"in_app": True, "email": True, "email_min_severity": "warning", "email_recipients": []},
}


@pytest.fixture
def account(tmp_path, cli, api, sql):
    manifest = prepare_mini(tmp_path)
    cli("pipeline", "--source", "dataset", "--manifest", manifest, "--as-of", "2026-01-02")
    api.get("/accounts")
    acc = str(sql("SELECT id FROM accounts WHERE external_id='ACC1'")[0]["id"])
    return {"id": acc, "manifest": manifest}


def _put(api, account_id, **changes):
    body = {**DEFAULTS, **changes}
    return api.put(f"/accounts/{account_id}/settings", json=body)


def _fields(response):
    return {e["field"]: e["message"] for e in response.json()["errors"]}


def test_get_returns_defaults(account, api):
    body = api.get(f"/accounts/{account['id']}/settings").json()
    for key, value in DEFAULTS.items():
        assert body[key] == value, key
    assert "updated_at" in body


def test_put_round_trip(account, api):
    response = _put(api, account["id"], method="mad", window_days=28, threshold=3.5,
                    channels={**DEFAULTS["channels"], "email_recipients": ["meera@example.com"]})
    assert response.status_code == 200
    body = api.get(f"/accounts/{account['id']}/settings").json()
    assert (body["method"], body["window_days"], body["threshold"]) == ("mad", 28, 3.5)
    assert body["channels"]["email_recipients"] == ["meera@example.com"]


def test_threshold_out_of_range(account, api):
    response = _put(api, account["id"], threshold=9)
    assert response.status_code == 422
    assert _fields(response)["threshold"] == "Threshold must be between 2.0 and 5.0"


def test_min_history_longer_than_window(account, api):
    response = _put(api, account["id"], min_history_days=20)
    assert response.status_code == 422 and "min_history_days" in _fields(response)


def test_invalid_recipient_email(account, api):
    response = _put(api, account["id"], channels={**DEFAULTS["channels"], "email_recipients": ["not-an-email"]})
    assert response.status_code == 422
    assert any("email_recipients" in field for field in _fields(response))


def test_history_records_each_changed_field(account, api):
    _put(api, account["id"], method="mad", threshold=3.0)
    items = api.get(f"/accounts/{account['id']}/settings/history").json()["items"]
    changed = {i["field"]: i for i in items}
    assert set(changed) == {"method", "threshold"}
    assert changed["method"]["old_value"] == "zscore" and changed["method"]["new_value"] == "mad"
    assert changed["threshold"]["changed_by"] == "tester@example.com"
    assert changed["threshold"]["changed_at"]


def test_new_settings_apply_to_the_next_detection(account, api, cli, sql):
    assert _put(api, account["id"], method="mad", window_days=28, threshold=3.5).status_code == 200
    cli("demo", "seed", "--manifest", account["manifest"], "--until", "2026-01-26")
    rows = sql("SELECT an.method, an.rule, an.threshold, an.baseline_days FROM anomalies an "
               "JOIN campaigns c ON c.id = an.campaign_id "
               "WHERE c.external_id='C1' AND an.metric='cost' AND an.metric_date='2026-01-25'")
    assert rows, "spike still detected with MAD"
    assert rows[0]["method"] == "mad" and rows[0]["rule"] == "mad"
    assert float(rows[0]["threshold"]) == 3.5
    assert 14 < rows[0]["baseline_days"] <= 28


def test_in_app_channel_off_means_no_in_app_notifications(account, api, cli, sql):
    channels = {**DEFAULTS["channels"], "in_app": False}
    assert _put(api, account["id"], channels=channels).status_code == 200
    cli("demo", "seed", "--manifest", account["manifest"], "--until", "2026-01-26")
    count = sql("SELECT count(*) AS n FROM notifications n JOIN alerts a ON a.id = n.alert_id "
                "JOIN accounts acc ON acc.id = a.account_id "
                "WHERE acc.external_id='ACC1' AND n.channel='in_app'")[0]["n"]
    assert count == 0

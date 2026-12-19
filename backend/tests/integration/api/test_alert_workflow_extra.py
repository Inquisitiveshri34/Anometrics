"""PR-18 extra tests: idempotency, system-only statuses, bulk limits, notification privacy."""

from __future__ import annotations

import pytest

from tests.helpers.mini import quick_seed

pytestmark = pytest.mark.integration


def _alert(sql, campaign="C1", day="2026-01-25"):
    return str(
        sql(
            "SELECT a.id FROM alerts a JOIN campaigns c ON c.id = a.campaign_id "
            "WHERE c.external_id = :c AND a.metric_date = :d",
            c=campaign,
            d=day,
        )[0]["id"]
    )


def _events(sql, alert_id):
    return sql(
        "SELECT count(*) AS n FROM alert_events "
        "WHERE alert_id = :a AND event_type = 'status_changed'",
        a=alert_id,
    )[0]["n"]


def test_patch_to_the_same_status_is_idempotent(tmp_path, cli, api, sql):
    quick_seed(cli, tmp_path)
    alert_id = _alert(sql)
    body = {"status": "acknowledged", "note": "first"}
    assert api.patch(f"/alerts/{alert_id}", json=body).status_code == 200
    again = api.patch(f"/alerts/{alert_id}", json={"status": "acknowledged", "note": "second"})
    assert again.status_code == 200 and again.json()["status"] == "acknowledged"
    assert _events(sql, alert_id) == 1
    note = sql("SELECT status_note FROM alerts WHERE id = :a", a=alert_id)[0]["status_note"]
    assert note == "first"


def test_users_cannot_set_retracted(tmp_path, cli, api, sql):
    quick_seed(cli, tmp_path)
    alert_id = _alert(sql)
    response = api.patch(f"/alerts/{alert_id}", json={"status": "retracted"})
    assert response.status_code in (409, 422)
    assert sql("SELECT status FROM alerts WHERE id = :a", a=alert_id)[0]["status"] == "open"


def test_bulk_with_more_than_100_ids_is_rejected(tmp_path, cli, api, sql):
    quick_seed(cli, tmp_path)
    ids = [f"00000000-0000-0000-0000-{n:012d}" for n in range(101)]
    response = api.post("/alerts/bulk-status", json={"alert_ids": ids, "status": "acknowledged"})
    assert response.status_code == 422


def test_bulk_reports_invalid_transitions(tmp_path, cli, api, sql):
    quick_seed(cli, tmp_path)
    alert_id = _alert(sql)
    api.patch(f"/alerts/{alert_id}", json={"status": "dismissed"})
    body = api.post(
        "/alerts/bulk-status", json={"alert_ids": [alert_id], "status": "acknowledged"}
    ).json()
    assert body == {
        "updated": [],
        "failed": [{"id": alert_id, "code": "INVALID_STATUS_TRANSITION"}],
    }


def test_notifications_of_other_users_are_not_visible(tmp_path, cli, api, sql):
    quick_seed(cli, tmp_path)
    api.get("/accounts")
    alert_id = _alert(sql)
    other = sql(
        "INSERT INTO users (email, password_hash) VALUES ('other@example.com', 'x') RETURNING id"
    )[0]["id"]
    foreign = sql(
        "INSERT INTO notifications (alert_id, user_id, channel, recipient, alert_severity, status) "
        "SELECT id, :u, 'in_app', 'other', severity, 'sent' FROM alerts WHERE id = :a RETURNING id",
        u=other,
        a=alert_id,
    )[0]["id"]
    ids = {n["id"] for n in api.get("/notifications").json()["items"]}
    assert str(foreign) not in ids
    assert api.post(f"/notifications/{foreign}/read").status_code == 404
    assert sql("SELECT read_at FROM notifications WHERE id = :i", i=foreign)[0]["read_at"] is None


def test_muted_until_shows_on_the_campaign(tmp_path, cli, api, sql):
    quick_seed(cli, tmp_path)
    campaign = str(sql("SELECT id FROM campaigns WHERE external_id='C1'")[0]["id"])
    assert api.get(f"/campaigns/{campaign}").json()["muted_until"] is None
    created = api.post(f"/campaigns/{campaign}/mutes", json={"days": 1}).json()
    assert api.get(f"/campaigns/{campaign}").json()["muted_until"] is not None
    api.delete(f"/campaigns/{campaign}/mutes/{created['id']}")
    assert api.get(f"/campaigns/{campaign}").json()["muted_until"] is None


def test_ending_an_unknown_mute_is_404(tmp_path, cli, api, sql):
    quick_seed(cli, tmp_path)
    campaign = str(sql("SELECT id FROM campaigns WHERE external_id='C1'")[0]["id"])
    unknown = "00000000-0000-0000-0000-000000000000"
    assert api.delete(f"/campaigns/{campaign}/mutes/{unknown}").status_code == 404

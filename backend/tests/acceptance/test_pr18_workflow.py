"""PR-18 acceptance tests: status workflow, bulk updates, mutes, notifications."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from tests.helpers.mini import prepare_mini, quick_seed

pytestmark = pytest.mark.integration


def _alert(sql, campaign="C1", day="2026-01-25"):
    return str(sql("SELECT a.id FROM alerts a JOIN campaigns c ON c.id = a.campaign_id "
                   "WHERE c.external_id = :c AND a.metric_date = :d", c=campaign, d=day)[0]["id"])


@pytest.mark.parametrize(("source", "target", "allowed"), [
    ("open", "acknowledged", True), ("open", "dismissed", True), ("open", "false_positive", True),
    ("acknowledged", "dismissed", True), ("acknowledged", "false_positive", True),
    ("acknowledged", "open", False), ("dismissed", "open", False), ("false_positive", "open", False),
    ("open", "retracted", False), ("dismissed", "acknowledged", False),
])
def test_transition_table(source, target, allowed):
    from anometrics.alerts.workflow import can_transition

    assert can_transition(source, target) is allowed


def test_acknowledge_with_note_records_who_and_when(tmp_path, cli, api, sql):
    quick_seed(cli, tmp_path)
    alert_id = _alert(sql)
    response = api.patch(f"/alerts/{alert_id}", json={"status": "acknowledged", "note": "Budget typo fixed"})
    assert response.status_code == 200 and response.json()["status"] == "acknowledged"
    row = sql("SELECT a.status, a.status_note, a.status_changed_at, u.email FROM alerts a "
              "JOIN users u ON u.id = a.status_changed_by WHERE a.id = :a", a=alert_id)[0]
    assert row["status_note"] == "Budget typo fixed" and row["email"] == "tester@example.com"
    assert row["status_changed_at"] is not None
    event = sql("SELECT from_value, to_value, note FROM alert_events WHERE alert_id = :a "
                "AND event_type = 'status_changed'", a=alert_id)
    assert event == [{"from_value": "open", "to_value": "acknowledged", "note": "Budget typo fixed"}]


def test_invalid_transition_is_conflict(tmp_path, cli, api, sql):
    quick_seed(cli, tmp_path)
    alert_id = _alert(sql)
    assert api.patch(f"/alerts/{alert_id}", json={"status": "dismissed"}).status_code == 200
    response = api.patch(f"/alerts/{alert_id}", json={"status": "open"})
    assert response.status_code == 409 and response.json()["code"] == "INVALID_STATUS_TRANSITION"


def test_bulk_status_reports_partial_results(tmp_path, cli, api, sql):
    quick_seed(cli, tmp_path)
    good = _alert(sql)
    missing = "00000000-0000-0000-0000-000000000000"
    body = api.post("/alerts/bulk-status", json={"alert_ids": [good, missing], "status": "acknowledged"}).json()
    assert body["updated"] == [good]
    assert body["failed"] == [{"id": missing, "code": "NOT_FOUND"}]


def test_mute_create_validate_and_end(tmp_path, cli, api, sql):
    quick_seed(cli, tmp_path)
    campaign = str(sql("SELECT id FROM campaigns WHERE external_id='C1'")[0]["id"])
    assert api.post(f"/campaigns/{campaign}/mutes", json={"days": 5}).status_code == 422
    created = api.post(f"/campaigns/{campaign}/mutes", json={"days": 3, "reason": "Sale launch"})
    assert created.status_code == 201
    ends_at = datetime.fromisoformat(created.json()["ends_at"].replace("Z", "+00:00"))
    expected = datetime.now(timezone.utc) + timedelta(days=3)
    assert abs((ends_at - expected).total_seconds()) < 120
    assert api.delete(f"/campaigns/{campaign}/mutes/{created.json()['id']}").status_code == 204
    assert sql("SELECT count(*) AS n FROM campaign_mutes WHERE ends_at > now()")[0]["n"] == 0


def test_muted_campaign_alert_is_stored_but_not_delivered(tmp_path, cli, api, sql):
    manifest = prepare_mini(tmp_path)
    cli("demo", "seed", "--manifest", manifest, "--until", "2026-01-24")
    api.get("/accounts")                       # creates the tester user linked to every account
    campaign = str(sql("SELECT id FROM campaigns WHERE external_id='C1'")[0]["id"])
    assert api.post(f"/campaigns/{campaign}/mutes", json={"days": 3}).status_code == 201
    cli("pipeline", "--source", "dataset", "--manifest", manifest, "--as-of", "2026-01-26")
    alert = sql("SELECT a.id, a.is_muted FROM alerts a JOIN campaigns c ON c.id = a.campaign_id "
                "WHERE c.external_id='C1' AND a.metric_date='2026-01-25'")[0]
    assert alert["is_muted"] is True
    statuses = {r["status"] for r in sql("SELECT status FROM notifications WHERE alert_id = :a", a=alert["id"])}
    assert statuses == {"skipped_muted"}


def test_expired_mute_does_not_block_notifications(tmp_path, cli, api, sql):
    manifest = prepare_mini(tmp_path)
    cli("demo", "seed", "--manifest", manifest, "--until", "2026-01-29")
    api.get("/accounts")
    campaign = str(sql("SELECT id FROM campaigns WHERE external_id='C2'")[0]["id"])
    api.post(f"/campaigns/{campaign}/mutes", json={"days": 1})
    sql("UPDATE campaign_mutes SET starts_at = now() - interval '2 minutes', "
        "ends_at = now() - interval '1 minute'")
    cli("pipeline", "--source", "dataset", "--manifest", manifest, "--as-of", "2026-01-31")
    alert = sql("SELECT a.id, a.is_muted FROM alerts a JOIN campaigns c ON c.id = a.campaign_id "
                "WHERE c.external_id='C2' AND a.metric_date='2026-01-30'")[0]
    assert alert["is_muted"] is False
    statuses = {r["status"] for r in sql("SELECT status FROM notifications WHERE alert_id = :a", a=alert["id"])}
    assert "sent" in statuses


def test_notifications_list_unread_count_and_read(tmp_path, cli, api, sql):
    manifest = prepare_mini(tmp_path)
    cli("pipeline", "--source", "dataset", "--manifest", manifest, "--as-of", "2026-01-02")
    api.get("/accounts")
    cli("demo", "seed", "--manifest", manifest, "--until", "2026-02-15")
    count = api.get("/notifications/unread-count").json()["count"]
    assert count >= 4
    items = api.get("/notifications", params={"unread": "true"}).json()["items"]
    assert len(items) == min(count, 25)
    assert {"id", "alert_id", "severity", "headline", "created_at", "read_at"} <= set(items[0])
    assert api.post(f"/notifications/{items[0]['id']}/read").status_code == 204
    assert api.get("/notifications/unread-count").json()["count"] == count - 1

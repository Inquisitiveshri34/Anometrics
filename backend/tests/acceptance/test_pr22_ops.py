"""PR-22 acceptance tests: backfill (dry run and real), detect lock message, status, job runs, admin."""
from __future__ import annotations

import pytest
from sqlalchemy import text

from tests.helpers.mini import quick_seed

pytestmark = pytest.mark.integration


def _counts(sql):
    return sql("SELECT (SELECT count(*) FROM anomalies) AS anomalies, (SELECT count(*) FROM alerts) AS alerts, "
               "(SELECT count(*) FROM notifications) AS notifications, "
               "(SELECT count(*) FROM daily_metrics) AS metrics")[0]


def _clear_acc1_alerts(sql):
    sql("DELETE FROM notifications WHERE alert_id IN (SELECT id FROM alerts WHERE account_id = "
        "(SELECT id FROM accounts WHERE external_id='ACC1'))")
    sql("DELETE FROM alert_events WHERE alert_id IN (SELECT id FROM alerts WHERE account_id = "
        "(SELECT id FROM accounts WHERE external_id='ACC1'))")
    sql("DELETE FROM anomalies WHERE campaign_id IN (SELECT c.id FROM campaigns c JOIN accounts a "
        "ON a.id = c.account_id WHERE a.external_id='ACC1')")
    sql("DELETE FROM alerts WHERE account_id = (SELECT id FROM accounts WHERE external_id='ACC1')")


def test_backfill_dry_run_changes_nothing(tmp_path, cli, sql):
    quick_seed(cli, tmp_path)
    _clear_acc1_alerts(sql)
    before = _counts(sql)
    runs_before = sql("SELECT count(*) AS n FROM job_runs")[0]["n"]
    result = cli("backfill", "--account", "ACC1", "--from", "2026-01-20", "--to", "2026-01-31", "--dry-run")
    assert "DRY RUN" in result.output
    assert "anomalies" in result.output.lower()
    assert _counts(sql) == before
    assert sql("SELECT count(*) AS n FROM job_runs")[0]["n"] == runs_before


def test_backfill_recreates_history_without_notifying(tmp_path, cli, sql):
    quick_seed(cli, tmp_path)
    _clear_acc1_alerts(sql)
    notifications_before = _counts(sql)["notifications"]
    cli("backfill", "--account", "ACC1", "--from", "2026-01-20", "--to", "2026-01-31")
    spike = sql("SELECT an.status FROM anomalies an JOIN campaigns c ON c.id = an.campaign_id "
                "WHERE c.external_id='C1' AND an.metric='cost' AND an.metric_date='2026-01-25'")
    zero = sql("SELECT an.rule FROM anomalies an JOIN campaigns c ON c.id = an.campaign_id "
               "WHERE c.external_id='C2' AND an.metric='conversions' AND an.metric_date='2026-01-30'")
    assert spike and spike[0]["status"] == "active"
    assert zero
    assert _counts(sql)["notifications"] == notifications_before


def test_detect_reports_a_held_lock(tmp_path, cli, sql, db):
    quick_seed(cli, tmp_path)
    account_id = str(sql("SELECT id FROM accounts WHERE external_id='ACC1'")[0]["id"])
    key = "SELECT %s(hashtextextended('detect:' || CAST(:a AS text), 0))"
    with db.connect() as holder:
        holder.execute(text(key % "pg_advisory_lock"), {"a": account_id})
        result = cli("detect", "--as-of", "2026-02-15", "--account", "ACC1", expect_exit=1)
        holder.execute(text(key % "pg_advisory_unlock"), {"a": account_id})
    assert "Another detect run is in progress for this account" in result.output


def test_status_fresh_failed_and_stale(tmp_path, cli, api, sql):
    quick_seed(cli, tmp_path)
    fresh = api.get("/status").json()
    assert fresh["data_stale"] is False and fresh["last_success_at"]

    sql("INSERT INTO job_runs (job_type, trigger, status, started_at, finished_at, error_code) "
        "VALUES ('pipeline', 'schedule', 'failed', now(), now(), 'AUTH_FAILED')")
    failed = api.get("/status").json()
    assert failed["data_stale"] is True and failed["reason"] == "last_run_failed"
    assert failed["message"].startswith("Data may be out of date: last update failed at")
    assert failed["latest_run"]["error_code"] == "AUTH_FAILED"

    sql("DELETE FROM job_runs WHERE status = 'failed'")
    sql("UPDATE job_runs SET started_at = now() - interval '28 hours', finished_at = now() - interval '27 hours'")
    stale = api.get("/status").json()
    assert stale["data_stale"] is True and stale["reason"] == "no_recent_success"
    assert stale["message"] == "No data update in the last 26 hours."


def test_job_runs_list_and_detail(tmp_path, cli, api):
    quick_seed(cli, tmp_path)
    items = api.get("/job-runs", params={"job_type": "pipeline"}).json()["items"]
    assert items and {"id", "job_type", "trigger", "status", "started_at", "finished_at"} <= set(items[0])
    detail = api.get(f"/job-runs/{items[0]['id']}").json()
    assert {c["job_type"] for c in detail["children"]} >= {"ingest", "detect", "notify"}


def test_admin_backfill_requires_admin(tmp_path, cli, api, sql):
    quick_seed(cli, tmp_path)
    account_id = str(sql("SELECT id FROM accounts WHERE external_id='ACC1'")[0]["id"])
    body = {"account_id": account_id, "from": "2026-01-20", "to": "2026-01-22", "dry_run": True, "notify": False}
    accepted = api.post("/admin/jobs/backfill", json=body)              # the test user is an admin
    assert accepted.status_code == 202 and accepted.json()["run_id"]

    cli("users", "add", "meera@example.com", "--password", "correct-horse-battery")
    cli("users", "link", "meera@example.com", "--account", "ACC1")
    token = api.post("/auth/login", auth=False,
                     json={"email": "meera@example.com", "password": "correct-horse-battery"}).json()["access_token"]
    forbidden = api.post("/admin/jobs/backfill", auth=False, json=body, headers={"Authorization": f"Bearer {token}"})
    assert forbidden.status_code == 403 and forbidden.json()["code"] == "FORBIDDEN"

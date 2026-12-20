"""Job runs scope, admin triggers and status wording beyond the locked acceptance tests."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from sqlalchemy import Engine, text

from tests.helpers.mini import quick_seed

pytestmark = pytest.mark.integration

Sql = Callable[..., list[dict[str, Any]]]
PASSWORD = "correct-horse-battery"


def _login_as(api: Any, cli: Any, email: str, account: str) -> dict[str, str]:
    cli("users", "add", email, "--password", PASSWORD)
    cli("users", "link", email, "--account", account)
    token = api.post("/auth/login", auth=False, json={"email": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {token.json()['access_token']}"}


def _account_id(sql: Sql, external_id: str) -> str:
    return str(sql("SELECT id FROM accounts WHERE external_id = :e", e=external_id)[0]["id"])


def test_job_runs_of_out_of_scope_accounts_are_not_listed(
    tmp_path: Any, cli: Any, api: Any, sql: Sql
) -> None:
    quick_seed(cli, tmp_path)
    sql(
        "INSERT INTO job_runs (job_type, trigger, status, started_at, finished_at, account_id) "
        "VALUES ('backfill', 'manual', 'succeeded', now(), now(), "
        "(SELECT id FROM accounts WHERE external_id = 'ACC2'))"
    )
    secret = sql("SELECT id FROM job_runs WHERE job_type = 'backfill'")[0]["id"]
    headers = _login_as(api, cli, "meera@example.com", "ACC1")

    listed = api.get("/job-runs", auth=False, headers=headers, params={"job_type": "backfill"})
    assert listed.status_code == 200 and listed.json()["items"] == []
    assert listed.json()["total"] == 0
    assert api.get(f"/job-runs/{secret}", auth=False, headers=headers).status_code == 404
    assert api.get(f"/job-runs/{secret}").status_code == 200  # the admin sees every account


def test_a_pipeline_detail_hides_the_children_of_other_accounts(
    tmp_path: Any, cli: Any, api: Any, sql: Sql
) -> None:
    quick_seed(cli, tmp_path)
    headers = _login_as(api, cli, "meera@example.com", "ACC1")
    acc1 = _account_id(sql, "ACC1")
    pipeline = api.get("/job-runs", auth=False, headers=headers, params={"job_type": "pipeline"})
    run_id = pipeline.json()["items"][0]["id"]

    detail = api.get(f"/job-runs/{run_id}", auth=False, headers=headers).json()
    assert detail["children"]
    assert {c["account_id"] for c in detail["children"]} <= {None, acc1}
    full = api.get(f"/job-runs/{run_id}").json()
    assert len(full["children"]) > len(detail["children"])


def test_job_runs_filter_by_status_and_validate_the_type(
    tmp_path: Any, cli: Any, api: Any, sql: Sql
) -> None:
    quick_seed(cli, tmp_path)
    sql(
        "INSERT INTO job_runs (job_type, trigger, status, started_at, finished_at, error_code, "
        "error_message) VALUES ('pipeline', 'schedule', 'failed', now(), now(), 'PIPELINE_FAILED', "
        "'/srv/secret/path exploded')"
    )
    failed = api.get("/job-runs", params={"status": "failed"}).json()["items"]
    assert len(failed) == 1 and failed[0]["error_code"] == "PIPELINE_FAILED"
    assert "secret" not in failed[0]["error_message"]  # unexpected failures show generic text
    assert api.get("/job-runs", params={"job_type": "nonsense"}).status_code == 422


def test_admin_pipeline_with_a_dataset_needs_a_manifest(tmp_path: Any, cli: Any, api: Any) -> None:
    quick_seed(cli, tmp_path)
    missing = api.post("/admin/jobs/pipeline", json={"source": "dataset"})
    assert missing.status_code == 422 and missing.json()["code"] == "VALIDATION_FAILED"
    absent = api.post(
        "/admin/jobs/pipeline", json={"source": "dataset", "manifest": str(tmp_path / "x.yaml")}
    )
    assert absent.status_code == 422


def test_admin_pipeline_runs_and_is_listed(tmp_path: Any, cli: Any, api: Any) -> None:
    manifest = quick_seed(cli, tmp_path)
    accepted = api.post(
        "/admin/jobs/pipeline", json={"source": "dataset", "manifest": str(manifest)}
    )
    assert accepted.status_code == 202
    run = api.get(f"/job-runs/{accepted.json()['run_id']}").json()
    assert run["job_type"] == "pipeline" and run["trigger"] == "api"
    assert run["status"] == "succeeded"


def test_admin_pipeline_is_forbidden_for_a_normal_user(tmp_path: Any, cli: Any, api: Any) -> None:
    manifest = quick_seed(cli, tmp_path)
    headers = _login_as(api, cli, "meera@example.com", "ACC1")
    response = api.post(
        "/admin/jobs/pipeline",
        auth=False,
        headers=headers,
        json={"source": "dataset", "manifest": str(manifest)},
    )
    assert response.status_code == 403 and response.json()["code"] == "FORBIDDEN"


def test_admin_backfill_dry_run_keeps_a_record_and_changes_nothing(
    tmp_path: Any, cli: Any, api: Any, sql: Sql
) -> None:
    quick_seed(cli, tmp_path)
    before = sql("SELECT (SELECT count(*) FROM anomalies) AS a, (SELECT count(*) FROM alerts) AS b")
    body = {
        "account_id": _account_id(sql, "ACC1"),
        "from": "2026-01-20",
        "to": "2026-01-31",
        "dry_run": True,
        "notify": False,
    }
    run_id = api.post("/admin/jobs/backfill", json=body).json()["run_id"]
    run = api.get(f"/job-runs/{run_id}").json()
    assert run["job_type"] == "backfill" and run["status"] == "succeeded"
    assert run["details"]["dry_run"] is True and run["children"] == []
    after = sql("SELECT (SELECT count(*) FROM anomalies) AS a, (SELECT count(*) FROM alerts) AS b")
    assert after == before


def test_admin_backfill_rejects_a_long_range_and_other_accounts(
    tmp_path: Any, cli: Any, api: Any, sql: Sql
) -> None:
    quick_seed(cli, tmp_path)
    body = {"account_id": _account_id(sql, "ACC1"), "from": "2025-01-01", "to": "2026-02-10"}
    refused = api.post("/admin/jobs/backfill", json=body)
    assert refused.status_code == 422 and refused.json()["code"] == "VALIDATION_FAILED"

    cli("users", "add", "boss@example.com", "--password", PASSWORD, "--admin")
    cli("users", "link", "boss@example.com", "--account", "ACC1")
    token = api.post(
        "/auth/login", auth=False, json={"email": "boss@example.com", "password": PASSWORD}
    )
    headers = {"Authorization": f"Bearer {token.json()['access_token']}"}
    other = {"account_id": _account_id(sql, "ACC2"), "from": "2026-01-20", "to": "2026-01-21"}
    response = api.post("/admin/jobs/backfill", auth=False, headers=headers, json=other)
    assert response.status_code == 404  # an admin still only reaches the accounts linked to them


def test_admin_backfill_is_refused_while_the_lock_is_held(
    tmp_path: Any, cli: Any, api: Any, sql: Sql, db: Engine
) -> None:
    quick_seed(cli, tmp_path)
    account_id = _account_id(sql, "ACC1")
    key = "SELECT %s(hashtextextended('ingest:' || CAST(:a AS text), 0))"
    body = {"account_id": account_id, "from": "2026-01-20", "to": "2026-01-21"}
    with db.connect() as holder:
        holder.execute(text(key % "pg_advisory_lock"), {"a": account_id})
        response = api.post("/admin/jobs/backfill", json=body)
        holder.execute(text(key % "pg_advisory_unlock"), {"a": account_id})
    assert response.status_code == 409 and response.json()["code"] == "JOB_ALREADY_RUNNING"


def test_status_message_uses_the_display_time_zone(
    tmp_path: Any, cli: Any, api: Any, sql: Sql
) -> None:
    quick_seed(cli, tmp_path)
    sql("DELETE FROM job_runs")  # so the run below is the latest one
    sql(
        "INSERT INTO job_runs (job_type, trigger, status, started_at, finished_at, error_code) "
        "VALUES ('ingest', 'schedule', 'partial', '2026-12-17 01:02:00+00', "
        "'2026-12-17 01:02:30+00', 'QUOTA_EXHAUSTED')"
    )
    status = api.get("/status").json()
    assert status["reason"] == "last_run_failed"
    assert status["message"] == (
        # 01:02 UTC is 06:32 in Asia/Kolkata
        "Data may be out of date: last update failed at 06:32 on 17 Dec 2026."
    )


def test_a_missing_manifest_leaves_a_failed_run_that_the_banner_shows(
    tmp_path: Any, cli: Any, api: Any, sql: Sql
) -> None:
    quick_seed(cli, tmp_path)
    result = cli(
        "pipeline", "--source", "dataset", "--manifest", tmp_path / "nope.yaml", expect_exit=1
    )
    shown = [ln for ln in result.output.splitlines() if not ln.startswith("{")]  # not log lines
    assert any(ln.startswith("MANIFEST_INVALID: cannot read") for ln in shown)
    assert any(ln.endswith("nope.yaml (file not found)") for ln in shown)
    assert "Errno" not in "\n".join(shown)  # the cause is not repeated; the log has the detail

    runs = sql(
        "SELECT status, error_code, error_message FROM job_runs "
        "WHERE parent_run_id IS NULL AND status = 'failed'"
    )
    assert len(runs) == 1 and runs[0]["error_code"] == "MANIFEST_INVALID"
    assert runs[0]["error_message"] == f"cannot read {tmp_path / 'nope.yaml'} (file not found)"

    status = api.get("/status").json()
    assert status["data_stale"] is True and status["reason"] == "last_run_failed"
    assert status["latest_run"]["error_code"] == "MANIFEST_INVALID"
    listed = api.get("/job-runs", params={"status": "failed"}).json()["items"]
    assert "nope.yaml" in listed[0]["error_message"]  # readable, not the generic text


def test_ingest_with_a_missing_manifest_is_recorded_too(tmp_path: Any, cli: Any, sql: Sql) -> None:
    quick_seed(cli, tmp_path)
    cli("ingest", "--source", "dataset", "--manifest", tmp_path / "nope.yaml", expect_exit=1)
    runs = sql("SELECT job_type, error_code FROM job_runs WHERE status = 'failed'")
    assert runs == [{"job_type": "ingest", "error_code": "MANIFEST_INVALID"}]


def test_admin_pipeline_with_an_unusable_manifest_records_a_failed_run(
    tmp_path: Any, cli: Any, api: Any
) -> None:
    quick_seed(cli, tmp_path)
    broken = tmp_path / "broken.yaml"
    broken.write_text("dataset_id: [not, a, manifest\n")
    accepted = api.post("/admin/jobs/pipeline", json={"source": "dataset", "manifest": str(broken)})
    assert accepted.status_code == 202
    run = api.get(f"/job-runs/{accepted.json()['run_id']}").json()
    assert run["status"] == "failed" and run["error_code"] == "MANIFEST_INVALID"
    assert api.get("/status").json()["reason"] == "last_run_failed"

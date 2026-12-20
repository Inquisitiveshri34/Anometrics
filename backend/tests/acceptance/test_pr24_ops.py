"""PR-24 acceptance tests: retention windows, Sunday retention in the pipeline, logs, rolling demo data."""
from __future__ import annotations

import csv
import json
import shutil
from datetime import date

import pytest
from typer.testing import CliRunner

from tests.helpers.db import REPO_ROOT
from tests.helpers.mini import prepare_mini

AS_OF = "2027-06-01"


def _seed_retention_rows(sql):
    acc = sql("INSERT INTO accounts (source, external_id, name, currency_code, time_zone) "
              "VALUES ('dataset', 'RET', 'Retention', 'INR', 'Asia/Kolkata') RETURNING id")[0]["id"]
    camp = sql("INSERT INTO campaigns (account_id, external_id, name, status) VALUES (:a, 'R1', 'R', 'ENABLED') "
               "RETURNING id", a=acc)[0]["id"]
    for day in ("2026-04-26", "2026-04-28"):
        sql("INSERT INTO daily_metrics (campaign_id, metric_date, impressions, clicks, cost_micros, conversions, "
            "conversion_value_micros) VALUES (:c, :d, 1, 1, 1, 0, 0)", c=camp, d=day)
    for day in ("2025-05-31", "2025-06-02"):
        alert = sql("INSERT INTO alerts (account_id, campaign_id, metric_date, severity, headline_metric, headline, "
                    "what_to_check) VALUES (:a, :c, :d, 'warning', 'cost', 'h', 'w') RETURNING id",
                    a=acc, c=camp, d=day)[0]["id"]
        sql("INSERT INTO alert_events (alert_id, event_type) VALUES (:al, 'created')", al=alert)
    for started in ("2027-03-02", "2027-03-04"):
        sql("INSERT INTO job_runs (job_type, trigger, status, started_at) VALUES ('ingest', 'manual', 'succeeded', :s)",
            s=started)
    user = sql("INSERT INTO users (email, password_hash) VALUES ('ret@example.com', 'x') RETURNING id")[0]["id"]
    for when in ("2027-05-01", "2027-05-03"):
        sql("INSERT INTO login_attempts (email, succeeded, attempted_at) VALUES ('ret@example.com', false, :w)", w=when)
        sql("INSERT INTO refresh_tokens (user_id, token_hash, family_id, expires_at) "
            "VALUES (:u, md5(random()::text), gen_random_uuid(), :w)", u=user, w=when)


@pytest.mark.integration
def test_retention_windows(cli, sql):
    _seed_retention_rows(sql)
    cli("retention", "run", "--as-of", AS_OF)
    assert [str(r["metric_date"]) for r in sql("SELECT metric_date FROM daily_metrics ORDER BY 1")] == ["2026-04-28"]
    assert [str(r["metric_date"]) for r in sql("SELECT metric_date FROM alerts ORDER BY 1")] == ["2025-06-02"]
    assert sql("SELECT count(*) AS n FROM alert_events")[0]["n"] == 1
    starts = [str(r["started_at"].date()) for r in sql(
        "SELECT started_at FROM job_runs WHERE job_type='ingest' ORDER BY 1")]
    assert starts == ["2027-03-04"]
    assert [str(r["attempted_at"].date()) for r in sql("SELECT attempted_at FROM login_attempts")] == ["2027-05-03"]
    assert [str(r["expires_at"].date()) for r in sql("SELECT expires_at FROM refresh_tokens")] == ["2027-05-03"]
    run = sql("SELECT status, details FROM job_runs WHERE job_type='retention'")[0]
    assert run["status"] == "succeeded" and run["details"]


@pytest.mark.integration
def test_pipeline_runs_retention_on_sundays_only(tmp_path, cli, sql):
    manifest = prepare_mini(tmp_path)
    cli("pipeline", "--source", "dataset", "--manifest", manifest, "--as-of", "2026-02-16")   # Monday
    assert sql("SELECT count(*) AS n FROM job_runs WHERE job_type='retention'")[0]["n"] == 0
    cli("pipeline", "--source", "dataset", "--manifest", manifest, "--as-of", "2026-02-15")   # Sunday
    child = sql("SELECT j.parent_run_id FROM job_runs j WHERE j.job_type='retention'")
    assert len(child) == 1 and child[0]["parent_run_id"] is not None


@pytest.mark.integration
def test_pipeline_logs_a_structured_finish_event(tmp_path, cli):
    manifest = prepare_mini(tmp_path)
    result = cli("pipeline", "--source", "dataset", "--manifest", manifest, "--as-of", "2026-01-10")
    events = [json.loads(line) for line in result.output.splitlines()
              if line.startswith("{") and "pipeline_finished" in line]
    assert events, "expected a JSON log line with event pipeline_finished"
    event = events[-1]
    assert event["event"] == "pipeline_finished"
    assert event["status"] == "succeeded" and event["run_id"] and isinstance(event["duration_ms"], (int, float))


def test_rolling_demo_dataset_ends_yesterday_and_is_stable(tmp_path):
    from anometrics.cli import app

    manifests = tmp_path / "manifests"
    manifests.mkdir()
    target = manifests / "demo_live.yaml"
    shutil.copy(REPO_ROOT / "data" / "manifests" / "demo_live.yaml", target)
    runner = CliRunner()

    def generate():
        result = runner.invoke(app, ["data", "generate", str(target), "--today", "2026-12-17"])
        assert result.exit_code == 0, result.output
        data = tmp_path / "raw" / "demo_live.csv"
        with data.open(newline="") as handle:
            dates = sorted({row["date"] for row in csv.DictReader(handle)})
        return dates, data.read_bytes()

    first_dates, first_bytes = generate()
    assert first_dates[0] == "2026-08-19" and first_dates[-1] == "2026-12-16"
    assert len(first_dates) == 120
    _, second_bytes = generate()
    assert first_bytes == second_bytes
    assert date.fromisoformat(first_dates[-1]).weekday() == 2

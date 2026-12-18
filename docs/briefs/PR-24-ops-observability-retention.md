# PR-24 — Failure alerts, retention, budget and live demo data

| Field | Value |
| --- | --- |
| Milestone | M7 Cloud (exit) |
| Branch | `ops/observability-retention` |
| Backlog | AN-095, AN-096, AN-097 |
| Requirements | NFR-09, NFR-12, NFR-13 |
| Depends on | PR-23 |
| Size | M |

## 1. Goal

The deployment tells the operator when it breaks, prunes old data on schedule, stays within budget, and always shows fresh demo data ending yesterday.

## 2. Context

Read NFR-09, NFR-12, NFR-13 and database-design §9. The pipeline runs daily in Cloud Run.

## 3. Files

**Add**

| File | Responsibility |
| --- | --- |
| `backend/anometrics/jobs/retention.py` | `run_retention(as_of: date)` deleting, relative to `as_of`: `daily_metrics` with `metric_date < as_of − 400 days`; alerts with `metric_date < as_of − 730 days` (cascades events/notifications) and their anomalies; `job_runs` with `started_at < as_of − 90 days`; `login_attempts` with `attempted_at < as_of − 30 days`; `refresh_tokens` with `expires_at < as_of − 30 days`. Records a `job_runs` row (`job_type='retention'`) with counts in `details` |
| `backend/anometrics/db/migrations/versions/20270301_0006_job_type_retention.py` | Adds `'retention'` to the `job_runs.job_type` CHECK |
| `data/manifests/demo_live.yaml` | Rolling synthetic dataset: `dataset_id: demo_live`, `date_range: {rolling_days: 120, end: yesterday}`, 2 accounts × 3 campaigns (same profiles as `synthetic_mini`), seed derived from the generation date, a few planted anomalies placed relative to the end date (e.g. 5, 12, 20 days before) |
| `deploy/scripts/monitoring.sh` | Log-based metric for `event="pipeline_finished"` with `status != "succeeded"` + alert policy emailing the operator; uptime check on `/api/v1/ready` |
| `deploy/scripts/budget.sh` | Billing budget with 50 / 90 / 100 % email thresholds (idempotent) |
| `docs/operations/runbook.md` | Re-run, backfill, rotate secrets, refresh the Google Ads token, monthly API-version check, restore |
| `docs/operations/monitoring-and-logging.md` | Log fields, where to look, alert policies |
| `backend/tests/acceptance/test_pr24_ops.py` | **Locked, §5.1** |
| `scripts/verify/pr-24.sh` | **Exact, §6** |

**Modify**

| File | Change |
| --- | --- |
| `backend/anometrics/cli.py` | Sub-app `retention` with `run [--as-of DATE]`; `data generate MANIFEST [--today DATE]` supports rolling manifests (default today = local today) |
| `backend/anometrics/sources/manifest.py`, `datagen/generator.py` | `date_range` may be `{rolling_days: N, end: yesterday}`; resolved with the generation/load date; seed = manifest seed + date ordinal so the same day gives the same file |
| `backend/anometrics/jobs/pipeline.py` | Runs retention as a child step when the run date is a **Sunday**; logs `pipeline_finished` with `run_id`, `status`, `duration_ms` and counts |
| `deploy/cloudrun/pipeline.job.yaml` | Generates `demo_live` (for today) and runs the pipeline for it plus any Google Ads accounts |
| `docs/requirements/non-functional-requirements.md` | Verification notes for NFR-09/12/13 |
| `CHANGELOG.md` | Unreleased: "Retention, failure alerts, budget, live demo data" |

## 4. Implementation notes

Retention uses `as_of` at 00:00 UTC as the reference instant for timestamp columns. Deletions are batched per table inside one transaction. The CLI calls `configure_logging()` at the start of every command, so JSON log lines go to the command's standard output (the locked log test reads them from there).

## 5. Tests

### 5.1 Locked acceptance tests — create exactly, never edit

`backend/tests/acceptance/test_pr24_ops.py`

```python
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
```

### 5.2 Additional tests you must write

- No log line ever contains a value of `JWT_SIGNING_KEY`, `GOOGLE_ADS_REFRESH_TOKEN` or `MAIL_PASSWORD` (set them to known strings and scan a pipeline run's output).
- Rolling manifests validate with `--today`; generating on a different day gives a different file.

## 6. Verify script — create exactly

`scripts/verify/pr-24.sh`

```bash
#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-24 verification (local part) =="

step "stack up" make up
for _ in $(seq 1 120); do curl -fsS "$API_BASE/health" >/dev/null 2>&1 && break; sleep 1; done
stack_up
step "migrate" make migrate
step "lint" make lint
step "all tests" make test
step "PR-24 locked tests" bash -c "cd backend && uv run pytest tests/acceptance/test_pr24_ops.py -q"
bash -n deploy/scripts/monitoring.sh && bash -n deploy/scripts/budget.sh && pass "ops scripts parse" || fail "ops script syntax"
step "retention runs on the compose database" anometrics retention run
for f in docs/operations/runbook.md docs/operations/monitoring-and-logging.md; do
  [ -s "$f" ] && pass "doc present: $f" || fail "doc missing: $f"
done

echo "Local PR-24 checks passed. Now do the cloud checks in section 7."
```

## 7. Manual checks before merge (cloud)

| # | Check | Expected |
| --- | --- | --- |
| 1 | `bash scripts/verify/pr-24.sh` | All PASS |
| 2 | Run `deploy/scripts/monitoring.sh` and `budget.sh` | Alert policy, uptime check and budget exist |
| 3 | Temporarily break the pipeline job (wrong argument), trigger it | Operator alert email arrives; restore the job |
| 4 | Next morning, open the live demo | Latest data is yesterday |

## 8. PR description (paste)

> **PR-24 — Observability and retention.** Weekly retention (Sunday) with run record, `retention run`, rolling `demo_live` dataset, structured `pipeline_finished` log, monitoring and budget scripts, runbook. Linked: AN-095–AN-097; NFR-09, NFR-12, NFR-13. Tested: `bash scripts/verify/pr-24.sh` all PASS; cloud checks done. Locked test changes: none.

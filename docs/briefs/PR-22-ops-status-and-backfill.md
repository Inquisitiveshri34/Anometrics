# PR-22 — Job status page, stale-data banner, backfill and admin triggers

| Field | Value |
| --- | --- |
| Milestone | M6 Google Ads and operations (exit) |
| Branch | `ops/status-and-backfill` |
| Backlog | AN-085, AN-086 |
| Stories / requirements | US-09, US-25, US-26; FR-20, FR-22 |
| Depends on | PR-17, PR-21 |
| Size | M |

## 1. Goal

Operators see at a glance whether data is fresh, browse recent job runs, and repair history safely with a backfill that has a dry-run mode — from the CLI and (admin only) from the API.

## 2. Context

`job_runs` records every ingest/detect/notify/pipeline run with parent/child links. Read data-flow §4.1 (backfill) and api-design §6.8–§6.9.

## 3. Files

**Add**

| File | Responsibility |
| --- | --- |
| `backend/anometrics/jobs/backfill.py` | `backfill(account_external_id, start, end, *, dry_run, notify)`: ingest the range, then for each date `d` from `start` to `end` (in order) run detection with `run_date = d + 1` (dirty = all dates in range); notifications only with `notify`; `dry_run` executes inside a transaction that is rolled back, then prints a summary: `DRY RUN — no changes saved`, rows that would change, anomalies that would be created / retracted, alerts that would be created |
| `backend/anometrics/jobs/runner.py` | `JobRunner` protocol; `LocalRunner` (FastAPI background task) — the cloud runner arrives in PR-23 |
| `backend/anometrics/services/status.py` | Stale rule (below) |
| `backend/anometrics/api/schemas/jobs.py` | Job run list item / detail; status response; backfill request |
| `backend/anometrics/api/routers/job_runs.py` | `GET /job-runs?job_type&status&page` (parent runs plus children for accounts in scope), `GET /job-runs/{run_id}` (with `children`) |
| `backend/anometrics/api/routers/status.py` | `GET /status` |
| `backend/anometrics/api/routers/admin.py` | `POST /admin/jobs/pipeline` `{source: "dataset" \| "google_ads" \| "all", manifest?}` and `POST /admin/jobs/backfill` `{account_id, from, to, dry_run, notify}` → 202 `{run_id}`; `require_admin` (403 otherwise); 409 `JOB_ALREADY_RUNNING` when the lock is held |
| `backend/tests/acceptance/test_pr22_ops.py` | **Locked, §5.1** |
| `frontend/src/app/features/jobs/jobs-page.ts/.html/.css` | `data-testid="jobs-page"`; table of the last 30 runs; rows `job-row` with `data-status`; expandable children; error message column |
| `frontend/src/app/features/jobs/jobs.routes.ts` | `/jobs`; nav link `nav-jobs` |
| `frontend/src/app/shared/components/stale-banner/stale-banner.ts/.html/.css` | `data-testid="stale-banner"`, `role="status"`, shows `/status.message` with a link to `/jobs`; polled on route change |
| Unit specs | `jobs-page.spec.ts`, `stale-banner.spec.ts` |
| `frontend/e2e/tests/status.spec.ts` | **Locked, §5.2** |
| `scripts/verify/pr-22.sh` | **Exact, §6** |

**Stale rule (`GET /status`)**

- Latest parent run (`pipeline` or `ingest`) has status `failed` or `partial` → `{"data_stale": true, "reason": "last_run_failed", "message": "Data may be out of date: last update failed at HH:MM on D Mon YYYY."}` (time in the app's display time zone, default Asia/Kolkata).
- Else no `succeeded` parent run finished in the last 26 hours → `{"data_stale": true, "reason": "no_recent_success", "message": "No data update in the last 26 hours."}`.
- Else `{"data_stale": false, "reason": null, "message": null}`. Always include `last_success_at` and `latest_run {id, status, error_code}`.

**Modify**

| File | Change |
| --- | --- |
| `backend/anometrics/cli.py` | `backfill --account EXTERNAL_ID --from DATE --to DATE [--dry-run] [--notify]`; `detect` prints `Another detect run is in progress for this account` and exits 1 when its lock is held |
| `backend/anometrics/main.py` | Register routers |
| `frontend/src/app/core/layout/app-shell.html`, `app.routes.ts` | Banner on every page; Jobs route and nav |
| `openapi/openapi.json`, `frontend/src/app/core/api/schema.d.ts` | Regenerated |
| `CHANGELOG.md` | Unreleased: "Job status page, stale-data banner, backfill with dry run, admin job triggers" |

## 4. Implementation notes

Backfill reuses the same ingest and detect code paths and locks as scheduled runs. The admin endpoint returns immediately; the run is visible on the Jobs page.

## 5. Tests

### 5.1 Locked backend acceptance tests — create exactly, never edit

`backend/tests/acceptance/test_pr22_ops.py`

```python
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
```

### 5.2 Locked E2E test — create exactly, never edit

`frontend/e2e/tests/status.spec.ts`

```ts
import { expect, test } from '../support/fixtures';

test('E2E-07: a failed update shows a banner that links to the jobs page', async ({ page, checkA11y }) => {
  await page.route('**/api/v1/status', (route) =>
    route.fulfill({
      json: {
        data_stale: true,
        reason: 'last_run_failed',
        message: 'Data may be out of date: last update failed at 06:32 on 17 Dec 2026.',
        last_success_at: '2026-12-16T01:04:10Z',
        latest_run: { id: '00000000-0000-0000-0000-000000000001', status: 'failed', error_code: 'AUTH_FAILED' },
      },
    }),
  );
  await page.goto('/overview');
  const banner = page.getByTestId('stale-banner');
  await expect(banner).toContainText('Data may be out of date: last update failed at 06:32');
  await banner.getByRole('link').click();
  await expect(page).toHaveURL(/\/jobs/);
  await expect(page.getByTestId('jobs-page')).toBeVisible();
  await checkA11y();
});

test('the jobs page lists recent runs and there is no banner when data is fresh', async ({ page }) => {
  await page.goto('/jobs');
  await expect(page.getByTestId('job-row').first()).toBeVisible();
  await expect(page.locator('[data-testid="job-row"][data-status="succeeded"]').first()).toBeVisible();
  await expect(page.getByTestId('stale-banner')).toHaveCount(0);
});
```

### 5.3 Additional tests you must write

- Backend: backfill of a range longer than 400 days → refused; `--notify` sends notifications for new alerts; admin pipeline trigger with `source=dataset` requires `manifest`; job runs of out-of-scope accounts are not listed.
- Frontend unit: banner hidden when fresh; job row expands children.

## 6. Verify script — create exactly

`scripts/verify/pr-22.sh`

```bash
#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-22 verification =="
need jq

step "stack up" make up
for _ in $(seq 1 120); do curl -fsS "$WEB_BASE" >/dev/null 2>&1 && curl -fsS "$API_BASE/health" >/dev/null 2>&1 && break; sleep 1; done
stack_up
step "migrate" make migrate
step "lint" make lint
step "all unit + integration tests" make test
step "PR-22 locked backend tests" bash -c "cd backend && uv run pytest tests/acceptance/test_pr22_ops.py -q"
step "API client regenerated" make api-client
git diff --quiet -- openapi/ frontend/src/app/core/api/ && pass "contract committed" || fail "commit regenerated contract"
step "E2E: whole suite" make e2e

before="$(psql_q "SELECT count(*) FROM anomalies")"
out="$(anometrics backfill --account ACC1 --from 2026-01-20 --to 2026-01-31 --dry-run)"
expect_contains "dry run banner printed" "$out" "DRY RUN"
expect_eq "dry run changed nothing" "$(psql_q "SELECT count(*) FROM anomalies")" "$before"

echo "All PR-22 checks passed."
```

## 7. Manual checks before merge

| # | Check | Expected |
| --- | --- | --- |
| 1 | `bash scripts/verify/pr-22.sh` | All PASS |
| 2 | Run a pipeline with a wrong manifest path, reload the app | Banner "Data may be out of date…" on every page |
| 3 | Log in as `meera@example.com` and call `POST /admin/jobs/pipeline` | 403 |

## 8. PR description (paste)

> **PR-22 — Operations.** Jobs page, stale-data banner and `/status`, job runs API, backfill with ordered re-scoring and dry run, admin-only job triggers, detect lock message. Linked: AN-085, AN-086; closes AC-25.1, AC-25.2, AC-26.1, AC-26.2. Tested: `bash scripts/verify/pr-22.sh` all PASS. Locked test changes: none. Closes #14.

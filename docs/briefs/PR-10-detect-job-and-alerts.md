# PR-10 — Detect job, anomalies, grouped alerts, pipeline and demo seed

| Field | Value |
| --- | --- |
| Milestone | M2 Detection |
| Branch | `detect/job-and-alerts` |
| Backlog | AN-030, AN-031 |
| Stories / requirements | US-14, US-16 (grouping); FR-09, FR-10 (in-app), FR-19; NFR-02 |
| Depends on | PR-06, PR-07, PR-09 |
| Size | L |

## 1. Goal

One command turns data into stored anomalies, **one grouped alert per campaign per day**, alert events and in-app notifications: `anometrics pipeline` (ingest → detect → notify). `anometrics demo seed` replays a dataset day by day so the local database looks like months of real use. CI proves the 4 anomalies planted in `synthetic_mini` are found.

## 2. Context

Ingest (PR-06), generator (PR-07) and the pure engine (PR-08/09) exist. Read `docs/architecture/data-flow.md` steps 5–7 and database-design §3.10–3.14.

## 3. Files

**Add**

| File | Responsibility |
| --- | --- |
| `backend/anometrics/db/models/alerts.py` | `Anomaly`, `Alert`, `AlertEvent`, `Notification`, `CampaignMute` models (exact columns, checks, unique keys and indexes from database-design §3.10–§3.14, §5) |
| `backend/anometrics/db/migrations/versions/20270115_0005_alerts.py` | Creates the 5 tables + partial indexes; reversible |
| `backend/anometrics/repositories/anomalies.py` | Load series as `DayRow`s from `v_campaign_daily`; load active flagged set; upsert anomalies on `(campaign_id, metric_date, metric)`; mark retracted |
| `backend/anometrics/repositories/alerts.py` | Upsert alert per `(campaign_id, metric_date)`; recompute severity (max of **active** anomalies) and headline metric; write `alert_events`; set `status='retracted'` when no active anomalies remain |
| `backend/anometrics/repositories/notifications.py` | Create in-app notifications (unique key makes it idempotent) |
| `backend/anometrics/repositories/settings.py` | Read `detection_settings` → `detect.DetectionSettings` |
| `backend/anometrics/alerts/__init__.py` | empty |
| `backend/anometrics/alerts/grouping.py` | Pure: headline anomaly choice (highest severity, then metric priority cost > conversions > clicks > cpa > cpc > cvr > ctr > impressions); `should_notify(previous_severity: Severity \| None, new_severity) -> bool` (new alert, or severity increased) |
| `backend/anometrics/alerts/templates/headlines.py` | **Minimal** headline: `"<Metric label> <is/fell to> … for <campaign> on <d Mon YYYY>."` — must contain the campaign name and the date. `what_to_check` placeholder `"See the alert details."` (PR-20 replaces both) |
| `backend/anometrics/jobs/detect.py` | `DetectJob` — §4.2 |
| `backend/anometrics/jobs/notify.py` | `NotifyJob` — in-app notifications for every user linked to the alert's account (`channel='in_app'`, `recipient` = user ID as text, `status='sent'`, `sent_at=now()`, `alert_severity` = alert severity) |
| `backend/anometrics/jobs/pipeline.py` | `PipelineJob` — §4.3 |
| `backend/anometrics/demo.py` | `seed_demo(...)` — §4.4 |
| `backend/tests/helpers/mini.py` | **Exact content, §5.1** |
| `backend/tests/acceptance/test_pr10_pipeline.py` | **Locked, §5.2** |
| `backend/tests/unit/alerts/__init__.py`, `test_grouping.py` | Your tests (§5.3) |
| `scripts/verify/pr-10.sh` | **Exact content, §6** |

**Modify**

| File | Change |
| --- | --- |
| `backend/anometrics/cli.py` | Commands `detect`, `pipeline`, sub-app `demo` with `seed` (options in `CLAUDE.md`) |
| `backend/anometrics/jobs/ingest.py` | Accept `parent_run_id`; return dirty dates per campaign |
| `Makefile` | `seed-demo` → `docker compose exec -T api anometrics demo seed --manifest ../data/manifests/synthetic_mini.yaml` |
| `docs/architecture/data-flow.md`, `docs/architecture/database-design.md` | Point to real modules / revision names |
| `CHANGELOG.md` | Unreleased: "Detect job, grouped alerts, in-app notifications, pipeline and demo seed" |

## 4. Behaviour

### 4.1 Run dates

`run_date` for an account = `--as-of` if given, else `local_today(account.time_zone, clock.now())`. Targets come from `detect.targets_for(run_date, settings, dirty_dates)`.

### 4.2 `DetectJob`

For each active account (advisory lock key `'detect:' || account_id`, same pattern as PR-06), for each campaign that has a `first_active_date`:
1. Load the series from `v_campaign_daily` for `[run_date − 2·W − 7, run_date − 1]` as `DayRow`s.
2. Load the active flagged set for the campaign.
3. `CampaignActivity(first_active_date, inactive_from=status_changed_on if status != 'ENABLED' else None)`.
4. `score_campaign(...)`; upsert anomalies (`status='active'`, `detect_run_id`); mark retractions `status='retracted'`.
5. For every affected `(campaign, date)`: upsert the alert, attach anomalies (`alert_id`), recompute severity/headline, write events: `created` (new alert), `anomaly_added`, `severity_increased`, `retracted`. Set `is_muted` if a mute is active now (mutes are created in PR-18; the table exists now).
6. Return the alert IDs that need notifying (`should_notify`), excluding muted ones.
Records a `job_runs` row (`job_type='detect'`) with `anomalies_created`, `anomalies_retracted`, `alerts_created`.

### 4.3 `PipelineJob` / CLI `pipeline`

`anometrics pipeline --source dataset --manifest PATH [--as-of DATE]`: parent `job_runs` row with `job_type='pipeline'`; runs ingest, detect (with dirty dates) and notify, each recording its own `job_runs` row with `parent_run_id` = the pipeline run. Exit code 0 when the pipeline row is `succeeded`, else 1.

### 4.4 `demo seed`

`anometrics demo seed --manifest PATH [--until DATE] [--fixture e2e]`:
1. If the data file is missing or its checksum differs, run `data generate` first.
2. For every `as_of` from `date_range.start + 1 day` to `--until` (default: `date_range.end + 1 day`) inclusive, run the pipeline with that `as_of`.
3. Print a summary (days replayed, anomalies, alerts).
(`--fixture e2e` is accepted and does nothing extra until PR-17.)

## 5. Tests

### 5.1 Helper — create exactly

`backend/tests/helpers/mini.py`

```python
"""Prepare an isolated copy of data/manifests/synthetic_mini.yaml in a temporary folder."""
from __future__ import annotations

import shutil
from pathlib import Path

from typer.testing import CliRunner

from tests.helpers.db import REPO_ROOT

MINI_SOURCE = REPO_ROOT / "data" / "manifests" / "synthetic_mini.yaml"


def prepare_mini(tmp_path: Path) -> Path:
    """Copy the mini manifest to <tmp>/manifests/, generate its CSV into <tmp>/raw/, return the manifest path."""
    from anometrics.cli import app

    target_dir = tmp_path / "manifests"
    target_dir.mkdir(parents=True, exist_ok=True)
    manifest = target_dir / MINI_SOURCE.name
    shutil.copy(MINI_SOURCE, manifest)
    result = CliRunner().invoke(app, ["data", "generate", str(manifest)])
    assert result.exit_code == 0, result.output
    return manifest
```

### 5.2 Locked acceptance tests — create exactly, never edit

`backend/tests/acceptance/test_pr10_pipeline.py`

```python
"""PR-10 acceptance tests: pipeline, anomalies, grouped alerts, events, notifications, idempotency."""
from __future__ import annotations

import csv
from datetime import date, timedelta

import pytest

from tests.helpers.datasets import daily_rows, write_dataset
from tests.helpers.mini import prepare_mini

pytestmark = pytest.mark.integration


@pytest.fixture
def seeded_mini(tmp_path, cli, sql):
    manifest = prepare_mini(tmp_path)
    # A user linked to ACC1 before seeding, so in-app notifications are created.
    cli("pipeline", "--source", "dataset", "--manifest", manifest, "--as-of", "2026-01-02")
    user = sql("INSERT INTO users (email, password_hash) VALUES ('meera@example.com', 'x') RETURNING id")[0]["id"]
    sql("INSERT INTO user_accounts (user_id, account_id) SELECT :u, id FROM accounts WHERE external_id='ACC1'", u=user)
    cli("demo", "seed", "--manifest", manifest, "--until", "2026-02-15")
    return manifest


def _labels(manifest):
    path = manifest.parent.parent / "labels" / "synthetic_mini.labels.csv"
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def test_all_planted_anomalies_are_detected(seeded_mini, sql):
    by_anomaly: dict[str, list[dict]] = {}
    for label in _labels(seeded_mini):
        by_anomaly.setdefault(label["anomaly_id"], []).append(label)
    assert sorted(by_anomaly) == ["M01", "M02", "M03", "M04"]
    for anomaly_id, labels in by_anomaly.items():
        metrics = [lab["metric"] for lab in labels]
        start = date.fromisoformat(labels[0]["start_date"])
        end = date.fromisoformat(labels[0]["end_date"]) + timedelta(days=1)
        found = sql(
            "SELECT an.metric, an.rule, an.metric_date FROM anomalies an "
            "JOIN campaigns c ON c.id = an.campaign_id "
            "WHERE c.external_id = :c AND an.status = 'active' "
            "AND an.metric = ANY(:metrics) AND an.metric_date BETWEEN :s AND :e",
            c=labels[0]["campaign"], metrics=metrics, s=start, e=end,
        )
        assert found, f"{anomaly_id} not detected (expected one of {metrics} between {start} and {end})"


def test_zero_out_is_caught_by_the_zero_conversion_rule(seeded_mini, sql):
    rows = sql(
        "SELECT an.rule, an.severity FROM anomalies an JOIN campaigns c ON c.id = an.campaign_id "
        "WHERE c.external_id='C2' AND an.metric='conversions' AND an.metric_date='2026-01-30'"
    )
    assert rows and rows[0]["severity"] == "critical"


def test_spike_day_has_one_grouped_critical_alert(seeded_mini, sql):
    alerts = sql(
        "SELECT a.id, a.severity, a.status, a.headline, a.headline_metric, a.account_id, c.account_id AS campaign_account "
        "FROM alerts a JOIN campaigns c ON c.id = a.campaign_id "
        "WHERE c.external_id='C1' AND a.metric_date='2026-01-25'"
    )
    assert len(alerts) == 1
    alert = alerts[0]
    assert alert["severity"] == "critical" and alert["status"] == "open"
    assert alert["headline_metric"] == "cost"
    assert "Campaign X" in alert["headline"]
    assert alert["account_id"] == alert["campaign_account"]
    linked = sql("SELECT count(*) AS n FROM anomalies WHERE alert_id = :a", a=alert["id"])[0]["n"]
    assert linked >= 2


def test_alert_events_and_in_app_notifications(seeded_mini, sql):
    alert = sql(
        "SELECT a.id FROM alerts a JOIN campaigns c ON c.id = a.campaign_id "
        "WHERE c.external_id='C1' AND a.metric_date='2026-01-25'"
    )[0]["id"]
    events = [e["event_type"] for e in sql("SELECT event_type FROM alert_events WHERE alert_id = :a", a=alert)]
    assert "created" in events
    notes = sql("SELECT channel, status, recipient FROM notifications WHERE alert_id = :a", a=alert)
    assert notes and all(n["channel"] == "in_app" for n in notes)
    # ACC2 alerts have no linked user, so they have no notifications
    acc2 = sql(
        "SELECT count(*) AS n FROM notifications n JOIN alerts a ON a.id = n.alert_id "
        "JOIN accounts acc ON acc.id = a.account_id WHERE acc.external_id='ACC2'"
    )[0]["n"]
    assert acc2 == 0


def test_rerunning_detection_creates_no_duplicates(seeded_mini, cli, sql):
    def counts():
        return sql(
            "SELECT (SELECT count(*) FROM anomalies) AS anomalies, (SELECT count(*) FROM alerts) AS alerts, "
            "(SELECT count(*) FROM notifications) AS notifications, (SELECT count(*) FROM alert_events) AS events"
        )[0]
    before = counts()
    cli("detect", "--as-of", "2026-02-15")
    cli("pipeline", "--source", "dataset", "--manifest", seeded_mini, "--as-of", "2026-02-15")
    assert counts() == before


def test_pipeline_run_records(seeded_mini, sql):
    pipeline = sql(
        "SELECT id, status FROM job_runs WHERE job_type='pipeline' ORDER BY started_at DESC LIMIT 1"
    )[0]
    assert pipeline["status"] == "succeeded"
    children = {r["job_type"] for r in sql("SELECT job_type FROM job_runs WHERE parent_run_id = :p", p=pipeline["id"])}
    assert {"ingest", "detect", "notify"} <= children


def test_revised_data_retracts_anomaly_and_alert(tmp_path, cli, sql):
    start, spike = date(2026, 1, 1), date(2026, 1, 25)
    spiky = daily_rows("ACC9", "C1", start, 30, name="Campaign R", overrides={spike: {"spend": 3880.0 * 4}})
    manifest = write_dataset(tmp_path, spiky, dataset_id="retract")
    cli("pipeline", "--source", "dataset", "--manifest", manifest, "--as-of", "2026-01-26")
    first = sql("SELECT status FROM anomalies WHERE metric='cost' AND metric_date=:d", d=spike)
    assert first and first[0]["status"] == "active"

    write_dataset(tmp_path, daily_rows("ACC9", "C1", start, 30, name="Campaign R"), dataset_id="retract")
    cli("pipeline", "--source", "dataset", "--manifest", manifest, "--as-of", "2026-01-27")
    after = sql("SELECT status FROM anomalies WHERE metric='cost' AND metric_date=:d", d=spike)
    assert after[0]["status"] == "retracted"
    alert = sql("SELECT a.id, a.status FROM alerts a WHERE a.metric_date=:d", d=spike)[0]
    assert alert["status"] == "retracted"
    events = [e["event_type"] for e in sql("SELECT event_type FROM alert_events WHERE alert_id=:a", a=alert["id"])]
    assert "retracted" in events
```

### 5.3 Additional tests you must write

- `test_grouping.py`: headline choice and tie-break order; `should_notify` truth table.
- Integration: two detect runs in parallel for one account → the second is `skipped_locked`; a muted campaign (insert into `campaign_mutes`) gets `is_muted = true` alerts and no notifications.

## 6. Verify script — create exactly

`scripts/verify/pr-10.sh`

```bash
#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-10 verification =="

step "stack up" make up
for _ in $(seq 1 90); do curl -fsS "$API_BASE/health" >/dev/null 2>&1 && break; sleep 1; done
stack_up
step "migrate" make migrate
step "lint" make lint
step "all tests" make test
step "PR-10 locked tests" bash -c "cd backend && uv run pytest tests/acceptance/test_pr10_pipeline.py -q"

info "resetting compose data and seeding synthetic_mini (takes about a minute)"
psql_q "TRUNCATE notifications, alert_events, anomalies, alerts, campaign_mutes, daily_metrics, job_runs, settings_history, detection_settings, user_accounts, campaigns, accounts CASCADE" >/dev/null
step "make seed-demo" make seed-demo

expect_eq "6 campaigns loaded" "$(psql_q "SELECT count(*) FROM campaigns")" "6"
expect_eq "45 days per campaign" "$(psql_q "SELECT count(DISTINCT metric_date) FROM daily_metrics")" "45"
crit="$(psql_q "SELECT count(*) FROM alerts WHERE severity='critical' AND status='open'")"
[ "$crit" -ge 4 ] && pass "at least 4 open critical alerts ($crit)" || fail "expected >= 4 critical alerts, got $crit"
expect_eq "budget spike alert on 2026-01-25" \
  "$(psql_q "SELECT count(*) FROM alerts a JOIN campaigns c ON c.id=a.campaign_id WHERE c.external_id='C1' AND a.metric_date='2026-01-25'")" "1"
before="$(psql_q "SELECT count(*) FROM anomalies")"
step "detect again" anometrics detect --as-of 2026-02-15
expect_eq "no duplicate anomalies after re-run" "$(psql_q "SELECT count(*) FROM anomalies")" "$before"

echo "All PR-10 checks passed."
```

## 7. Manual checks before merge

| # | Check | Expected |
| --- | --- | --- |
| 1 | `bash scripts/verify/pr-10.sh` | All PASS |
| 2 | `psql … -c "select metric_date, severity, headline from alerts order by metric_date"` | Readable headlines on the planted dates |
| 3 | `psql … -c "select metric, rule, round(z_score::numeric,1), severity from anomalies where metric_date='2026-01-25'"` | Cost (and CPC/clicks) anomalies with large z |

## 8. PR description (paste)

> **PR-10 — Detect job and grouped alerts.** Alert tables migration, detect job with locks/retractions, grouping into one alert per campaign-day with events, in-app notifications, `pipeline`, `detect` and `demo seed` commands; CI regression on `synthetic_mini`. Linked: AN-030, AN-031; closes AC-10.3 (mini), AC-14.1, AC-16.1, AC-16.2 (logic). Tested: `bash scripts/verify/pr-10.sh` all PASS. Locked test changes: none.

# PR-06 — Ingest job with upsert, lookback, gap-fill and locks

| Field | Value |
| --- | --- |
| Milestone | M1 Data foundation |
| Branch | `ingest/job` |
| Backlog | AN-014 – AN-018 |
| Stories / requirements | US-05 (dataset path), US-06, US-07, US-08, US-09, US-27; FR-04 – FR-06, FR-17, FR-23; NFR-02 |
| Depends on | PR-05 |
| Size | L |

## 1. Goal

`anometrics ingest` loads data from any source adapter into the database **idempotently**, records every run, re-fetches a lookback window to pick up late changes, fills true zero days, syncs account/campaign metadata, and never runs twice at once for the same account.

## 2. Context

Schema, manifest validation and `CsvDatasetSource` exist. Read `docs/architecture/data-flow.md` steps 1–4 and `docs/architecture/database-design.md` §3.7 (upsert SQL).

## 3. Files

**Add**

| File | Responsibility |
| --- | --- |
| `backend/anometrics/core/timeutil.py` | `local_today(tz_name: str, now_utc: datetime) -> date`; `local_yesterday(tz_name, now_utc) -> date`; `date_range(start: date, end: date) -> list[date]` (inclusive); `validate_tz(name) -> None` (raises `ValueError`) |
| `backend/anometrics/core/errors.py` | `class AnometricsError(Exception)` with `code: str` and `message: str`; subclasses as needed (`SourceError`, `LockNotAcquired`, …) |
| `backend/anometrics/repositories/__init__.py` | empty |
| `backend/anometrics/repositories/accounts.py` | Upsert account by `(source, external_id)`; ensure a default `detection_settings` row; get active accounts; get lookback days |
| `backend/anometrics/repositories/campaigns.py` | Upsert campaigns by `(account_id, external_id)`; set `status_changed_on` when status changes; maintain `first_active_date` |
| `backend/anometrics/repositories/metrics.py` | `upsert_daily_metrics(session, rows, run_id) -> list[tuple[UUID, date]]` using the exact SQL pattern in database-design §3.7 (no-op when unchanged, `revision + 1` when changed, returns dirty pairs); `gap_fill(session, account_id, start, end, run_id) -> int` |
| `backend/anometrics/repositories/jobs.py` | Create parent/child `job_runs`, update counts and status |
| `backend/anometrics/jobs/__init__.py` | empty |
| `backend/anometrics/jobs/context.py` | `RunContext(run_id, clock, logger)` |
| `backend/anometrics/jobs/locks.py` | `advisory_lock(connection, job_type: str, account_id: UUID)` context manager, **exact key expression in §4.4**; raises `LockNotAcquired` |
| `backend/anometrics/jobs/ingest.py` | `IngestJob` (§4) returning `IngestResult(run_id, status, dirty: dict[UUID, set[date]])` |
| `backend/tests/fakes/__init__.py`, `backend/tests/fakes/fake_source.py` | `FakeSource` implementing `SourceAdapter` with scripted rows and an optional exception per account |
| `backend/tests/acceptance/test_pr06_ingest.py` | **Locked, §5.1** |
| `backend/tests/integration/jobs/__init__.py`, `test_ingest_failures.py` | Your tests (§5.2) |
| `scripts/verify/pr-06.sh` | **Exact content, §6** |

**Modify**

| File | Change |
| --- | --- |
| `backend/anometrics/cli.py` | `ingest` command (§4.1) |
| `backend/anometrics/core/logging.py` | Helpers to bind `run_id` and `account_id` |
| `docs/architecture/data-flow.md` | Steps 2–4 reference the real modules |
| `CHANGELOG.md` | Unreleased: "Ingest job with idempotent upsert, lookback, gap-fill and run log" |

## 4. Behaviour (the locked tests depend on these rules)

### 4.1 CLI

`anometrics ingest --source dataset --manifest PATH [--as-of DATE] [--from DATE --to DATE] [--account EXTERNAL_ID]`

- `--source dataset` requires `--manifest`. (`google_ads` arrives in PR-21; until then it exits 2 with "not available yet".)
- Prints a summary table: account, range, rows read, upserted, filled, status.
- Exit code 0 when the parent run is `succeeded`; 1 when `partial` or `failed`.

### 4.2 Planning per account

- `today_local` = `--as-of` if given, else `local_today(account.time_zone, clock.now())`.
- Range:
  - `--from/--to` given → use them.
  - else if the account has **no** rows in `daily_metrics` yet → `start = source.earliest_date(account)` (if `None`: `today_local − 90 days`), `end = today_local − 1`.
  - else → `start = today_local − lookback_days` (from `detection_settings`, default 3), `end = today_local − 1`.

### 4.3 Per account, in one transaction

1. Acquire the advisory lock (§4.4). If not acquired → child run status `skipped_locked`, continue with the next account.
2. Upsert account metadata (name, currency, time zone) and ensure `detection_settings` exists.
3. Sync campaigns from `source.list_campaigns(account)`. When `status` changes, set `status_changed_on = today_local − 1`.
4. Fetch rows, upsert into `daily_metrics` (`last_run_id` = child run ID). Unchanged rows are not touched.
5. Update `first_active_date` = earliest date with any non-zero metric among non-filled rows.
6. If the fetch **succeeded**: gap-fill zero rows (`is_filled = true`) for every campaign whose status is `ENABLED`, for every date in the range that has no row, and that is `>= first_active_date` (and `>= status_changed_on` if the campaign changed back to ENABLED). Campaigns without a `first_active_date` get nothing.
7. Record counts on the child run: `rows_read`, `rows_upserted` (inserted + changed), `rows_filled`; status `succeeded`. On any exception: roll back this account, child status `failed`, `error_code`/`error_message` set; continue.

Parent run (`job_type='ingest'`, `account_id NULL`, `trigger='manual'` from the CLI): `succeeded` if all children succeeded, `failed` if all failed, otherwise `partial`.

### 4.4 Lock key (exact)

```sql
SELECT pg_try_advisory_lock(hashtextextended('ingest:' || CAST(:account_id AS text), 0))
```

and the matching `pg_advisory_unlock(...)` in a `finally`. (`detect` in PR-10 uses `'detect:'`.)

## 5. Tests

### 5.1 Locked acceptance tests — create exactly, never edit

`backend/tests/acceptance/test_pr06_ingest.py`

```python
"""PR-06 acceptance tests: ingest via the CLI, checked through the database."""
from __future__ import annotations

from datetime import date, datetime, timezone

import pytest
from sqlalchemy import text

from tests.helpers.datasets import daily_rows, write_dataset

pytestmark = pytest.mark.integration

START = date(2026, 1, 1)
AS_OF = "2026-01-21"


def _ingest(cli, manifest, as_of=AS_OF, expect_exit=0):
    return cli("ingest", "--source", "dataset", "--manifest", manifest, "--as-of", as_of,
               expect_exit=expect_exit)


def _metrics(sql):
    return sql(
        "SELECT c.external_id AS campaign, d.metric_date, d.impressions, d.clicks, d.cost_micros, "
        "d.conversions, d.revision, d.is_filled FROM daily_metrics d "
        "JOIN campaigns c ON c.id = d.campaign_id ORDER BY 1, 2"
    )


def _two_campaigns(days=20, **kwargs):
    return daily_rows("ACC1", "C1", START, days, **kwargs) + daily_rows("ACC1", "C2", START, days, spend=1200.0)


def test_initial_load_reads_full_history(tmp_path, cli, sql):
    _ingest(cli, write_dataset(tmp_path, _two_campaigns()))
    rows = _metrics(sql)
    assert len(rows) == 40
    first = next(r for r in rows if r["campaign"] == "C1" and r["metric_date"] == START)
    assert first["cost_micros"] == 3_880_000_000
    account = sql("SELECT source, external_id, currency_code, time_zone FROM accounts")[0]
    assert account == {"source": "dataset", "external_id": "ACC1",
                       "currency_code": "INR", "time_zone": "Asia/Kolkata"}
    assert sql("SELECT count(*) AS n FROM detection_settings")[0]["n"] == 1
    assert sql("SELECT count(*) AS n FROM campaigns")[0]["n"] == 2


def test_ingest_is_idempotent(tmp_path, cli, sql):
    manifest = write_dataset(tmp_path, _two_campaigns())
    _ingest(cli, manifest)
    snapshot = _metrics(sql)
    _ingest(cli, manifest)
    _ingest(cli, manifest)
    assert _metrics(sql) == snapshot
    assert all(r["revision"] == 0 for r in snapshot)
    parents = sql("SELECT status FROM job_runs WHERE job_type='ingest' AND account_id IS NULL")
    assert [p["status"] for p in parents] == ["succeeded"] * 3


def test_run_log_has_parent_and_child_with_counts(tmp_path, cli, sql):
    manifest = write_dataset(tmp_path, _two_campaigns())
    _ingest(cli, manifest)
    _ingest(cli, manifest)
    children = sql(
        "SELECT status, rows_read, rows_upserted, parent_run_id FROM job_runs "
        "WHERE job_type='ingest' AND account_id IS NOT NULL ORDER BY started_at"
    )
    assert len(children) == 2
    assert all(c["parent_run_id"] is not None and c["status"] == "succeeded" for c in children)
    assert children[0]["rows_upserted"] == 40
    assert children[1]["rows_upserted"] == 0
    assert children[1]["rows_read"] == 6  # lookback 3 days x 2 campaigns


def test_revised_value_inside_lookback_is_updated(tmp_path, cli, sql):
    _ingest(cli, write_dataset(tmp_path, _two_campaigns()))
    changed = {date(2026, 1, 19): {"conv": 20.0}}
    _ingest(cli, write_dataset(tmp_path, _two_campaigns(overrides=changed)))
    row = sql(
        "SELECT d.conversions, d.revision FROM daily_metrics d JOIN campaigns c ON c.id = d.campaign_id "
        "WHERE c.external_id='C1' AND d.metric_date='2026-01-19'"
    )[0]
    assert float(row["conversions"]) == 20.0 and row["revision"] == 1
    assert sql("SELECT count(*) AS n FROM daily_metrics WHERE revision > 0")[0]["n"] == 1


def test_change_outside_lookback_is_not_refetched(tmp_path, cli, sql):
    _ingest(cli, write_dataset(tmp_path, _two_campaigns()))
    changed = {date(2026, 1, 5): {"conv": 99.0}}
    _ingest(cli, write_dataset(tmp_path, _two_campaigns(overrides=changed)))
    row = sql(
        "SELECT d.conversions FROM daily_metrics d JOIN campaigns c ON c.id = d.campaign_id "
        "WHERE c.external_id='C1' AND d.metric_date='2026-01-05'"
    )[0]
    assert float(row["conversions"]) != 99.0


def test_missing_day_for_enabled_campaign_is_gap_filled(tmp_path, cli, sql):
    rows = daily_rows("ACC1", "C1", START, 20, skip={date(2026, 1, 10)})
    _ingest(cli, write_dataset(tmp_path, rows))
    filled = sql(
        "SELECT impressions, clicks, cost_micros, conversions, is_filled FROM daily_metrics "
        "WHERE metric_date='2026-01-10'"
    )
    assert len(filled) == 1
    assert filled[0]["is_filled"] is True
    assert (filled[0]["impressions"], filled[0]["clicks"], filled[0]["cost_micros"]) == (0, 0, 0)
    assert float(filled[0]["conversions"]) == 0.0


def test_paused_campaign_is_not_gap_filled(tmp_path, cli, sql):
    rows = (daily_rows("ACC1", "C1", START, 20)
            + daily_rows("ACC1", "C2", START, 20, status="PAUSED", skip={date(2026, 1, 10)}))
    _ingest(cli, write_dataset(tmp_path, rows))
    missing = sql(
        "SELECT count(*) AS n FROM daily_metrics d JOIN campaigns c ON c.id = d.campaign_id "
        "WHERE c.external_id='C2' AND d.metric_date='2026-01-10'"
    )
    assert missing[0]["n"] == 0


def test_no_gap_fill_before_first_activity(tmp_path, cli, sql):
    rows = daily_rows("ACC1", "C1", START, 20) + daily_rows("ACC1", "C3", date(2026, 1, 5), 16)
    _ingest(cli, write_dataset(tmp_path, rows))
    earliest = sql(
        "SELECT min(d.metric_date) AS first FROM daily_metrics d JOIN campaigns c ON c.id = d.campaign_id "
        "WHERE c.external_id='C3'"
    )[0]["first"]
    assert earliest == date(2026, 1, 5)
    assert sql("SELECT first_active_date FROM campaigns WHERE external_id='C3'")[0]["first_active_date"] == date(2026, 1, 5)


def test_campaign_rename_keeps_identity(tmp_path, cli, sql):
    _ingest(cli, write_dataset(tmp_path, _two_campaigns()))
    before = sql("SELECT id FROM campaigns WHERE external_id='C1'")[0]["id"]
    _ingest(cli, write_dataset(tmp_path, _two_campaigns(name="Search - Brand (renamed)")))
    after = sql("SELECT id, name FROM campaigns WHERE external_id='C1'")[0]
    assert after["id"] == before and after["name"] == "Search - Brand (renamed)"


def test_locked_account_is_skipped(tmp_path, cli, sql, db):
    manifest = write_dataset(tmp_path, _two_campaigns())
    _ingest(cli, manifest)
    account_id = str(sql("SELECT id FROM accounts")[0]["id"])
    key = "SELECT %s(hashtextextended('ingest:' || CAST(:a AS text), 0))"
    with db.connect() as holder:
        holder.execute(text(key % "pg_advisory_lock"), {"a": account_id})
        _ingest(cli, manifest, expect_exit=None)
        holder.execute(text(key % "pg_advisory_unlock"), {"a": account_id})
    latest_child = sql(
        "SELECT status FROM job_runs WHERE job_type='ingest' AND account_id IS NOT NULL "
        "ORDER BY started_at DESC LIMIT 1"
    )[0]
    assert latest_child["status"] == "skipped_locked"


@pytest.mark.parametrize(
    ("tz", "expected"),
    [
        ("Asia/Kolkata", date(2026, 3, 29)),
        ("Europe/London", date(2026, 3, 29)),
        ("America/Los_Angeles", date(2026, 3, 28)),
        ("Pacific/Auckland", date(2026, 3, 29)),
    ],
)
def test_local_today_by_time_zone(tz, expected):
    from anometrics.core.timeutil import local_today, local_yesterday

    now = datetime(2026, 3, 29, 0, 30, tzinfo=timezone.utc)
    assert local_today(tz, now) == expected
    assert (local_today(tz, now) - local_yesterday(tz, now)).days == 1
```

### 5.2 Additional tests you must write

`backend/tests/integration/jobs/test_ingest_failures.py` using `FakeSource` and `IngestJob` directly:
- An exception for account 2 of 3 → accounts 1 and 3 committed and `succeeded`; account 2 `failed` with `error_code`; parent `partial`; **no gap-filled rows** for account 2.
- A source that returns zero rows successfully for an enabled campaign with history → filled rows created for each day in range.
- Status change ENABLED → PAUSED sets `status_changed_on`.

## 6. Verify script — create exactly

`scripts/verify/pr-06.sh`

```bash
#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-06 verification =="

step "stack up" make up
for _ in $(seq 1 90); do curl -fsS "$API_BASE/health" >/dev/null 2>&1 && break; sleep 1; done
stack_up
step "migrate" make migrate
step "lint" make lint
step "all tests" make test
step "PR-06 locked tests" bash -c "cd backend && uv run pytest tests/acceptance/test_pr06_ingest.py -q"

info "loading a small dataset into the compose database"
docker compose exec -T api python - <<'PY'
from datetime import date
from pathlib import Path
from tests.helpers.datasets import daily_rows, write_dataset
rows = daily_rows("VERIFY", "C1", date(2026, 1, 1), 20) + daily_rows("VERIFY", "C2", date(2026, 1, 1), 20)
write_dataset(Path("/tmp/verify06"), rows, dataset_id="verify06")
PY
psql_q "DELETE FROM daily_metrics WHERE campaign_id IN (SELECT c.id FROM campaigns c JOIN accounts a ON a.id=c.account_id WHERE a.external_id='VERIFY')" >/dev/null

step "first ingest"  anometrics ingest --source dataset --manifest /tmp/verify06/verify06.yaml --as-of 2026-01-21
expect_eq "40 rows loaded" "$(psql_q "SELECT count(*) FROM daily_metrics d JOIN campaigns c ON c.id=d.campaign_id JOIN accounts a ON a.id=c.account_id WHERE a.external_id='VERIFY'")" "40"
step "second ingest" anometrics ingest --source dataset --manifest /tmp/verify06/verify06.yaml --as-of 2026-01-21
expect_eq "second run upserted nothing" \
  "$(psql_q "SELECT rows_upserted FROM job_runs WHERE job_type='ingest' AND account_id IS NOT NULL ORDER BY started_at DESC LIMIT 1")" "0"
expect_eq "no revisions after re-run" \
  "$(psql_q "SELECT count(*) FROM daily_metrics WHERE revision > 0 AND campaign_id IN (SELECT c.id FROM campaigns c JOIN accounts a ON a.id=c.account_id WHERE a.external_id='VERIFY')")" "0"

info "removing the VERIFY account so later UI tests only see demo data"
psql_q "DELETE FROM daily_metrics WHERE campaign_id IN (SELECT c.id FROM campaigns c JOIN accounts a ON a.id=c.account_id WHERE a.external_id='VERIFY')" >/dev/null
psql_q "DELETE FROM campaigns WHERE account_id IN (SELECT id FROM accounts WHERE external_id='VERIFY')" >/dev/null
psql_q "DELETE FROM accounts WHERE external_id='VERIFY'" >/dev/null

echo "All PR-06 checks passed."
```

## 7. Manual checks before merge

| # | Check | Expected |
| --- | --- | --- |
| 1 | `bash scripts/verify/pr-06.sh` | All PASS |
| 2 | Run the same ingest in two terminals at the same moment | One prints `skipped_locked` for the account |
| 3 | `psql … -c "select job_type, status, rows_read, rows_upserted, rows_filled from job_runs order by started_at desc limit 4"` | Parent and child rows with sensible counts |

## 8. PR description (paste)

> **PR-06 — Ingest job.** Per-account planning by time zone, idempotent upsert with revision tracking, 3-day lookback, gap-filling after successful fetches only, metadata sync, advisory locks, parent/child run records, `anometrics ingest`. Linked: AN-014–AN-018; closes AC-06.1, AC-06.4, AC-07.1, AC-07.2, AC-08.1–AC-08.3, AC-09.1, AC-27.1, AC-27.2. Tested: `bash scripts/verify/pr-06.sh` all PASS. Locked test changes: none.

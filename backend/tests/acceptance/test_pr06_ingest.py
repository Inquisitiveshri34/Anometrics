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

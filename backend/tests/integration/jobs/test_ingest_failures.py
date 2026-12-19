"""IngestJob behaviour the CLI-level acceptance tests cannot script: failures, edge cases."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest

from anometrics.core.errors import SourceError
from anometrics.jobs.ingest import IngestJob
from anometrics.sources.base import AccountInfo, CampaignInfo, MetricRow
from tests.fakes.fake_source import FakeSource

pytestmark = pytest.mark.integration

AS_OF = date(2026, 1, 21)
START = date(2026, 1, 1)


class TickingClock:
    """Moves forward one second per call so run records have a stable order."""

    def __init__(self) -> None:
        self._now = datetime(2026, 1, 21, 12, 0, tzinfo=UTC)

    def now(self) -> datetime:
        self._now += timedelta(seconds=1)
        return self._now


def _account(code: str) -> AccountInfo:
    return AccountInfo(code, f"Account {code}", "INR", "Asia/Kolkata")


def _rows(account: str, campaign: str, days: int = 20, skip: set[date] | None = None):
    return [
        MetricRow(
            account, campaign, START + timedelta(days=i), 1000, 40, 5_000_000, Decimal("2"), 0
        )
        for i in range(days)
        if not skip or START + timedelta(days=i) not in skip
    ]


def _job(source, db):
    return IngestJob(source, db, clock=TickingClock())


def test_failing_account_is_isolated_and_parent_is_partial(db, sql):
    accounts = [_account("A1"), _account("A2"), _account("A3")]
    source = FakeSource(
        accounts,
        {a.external_id: [CampaignInfo(f"{a.external_id}-C", "Camp", "ENABLED")] for a in accounts},
        _rows("A1", "A1-C", skip={date(2026, 1, 10)})
        + _rows("A2", "A2-C", skip={date(2026, 1, 10)})
        + _rows("A3", "A3-C"),
        errors={"A2": SourceError("boom")},
    )

    result = _job(source, db).run(as_of=AS_OF)

    assert result.status == "partial"
    children = {
        r["external_id"]: r
        for r in sql(
            "SELECT a.external_id, j.status, j.error_code FROM job_runs j "
            "JOIN accounts a ON a.id = j.account_id WHERE j.parent_run_id IS NOT NULL"
        )
    }
    assert children["A1"]["status"] == "succeeded"
    assert children["A3"]["status"] == "succeeded"
    assert children["A2"]["status"] == "failed"
    assert children["A2"]["error_code"] == "SOURCE_ERROR"
    per_account = {
        r["external_id"]: r["n"]
        for r in sql(
            "SELECT a.external_id, count(*) AS n FROM daily_metrics d "
            "JOIN campaigns c ON c.id = d.campaign_id JOIN accounts a ON a.id = c.account_id "
            "GROUP BY 1"
        )
    }
    assert per_account == {"A1": 20, "A3": 20}  # A1's missing day was filled; A2 wrote nothing
    assert sql("SELECT count(*) AS n FROM daily_metrics WHERE is_filled")[0]["n"] == 1


def test_all_accounts_failing_marks_parent_failed(db):
    source = FakeSource([_account("A1")], {}, [], errors={"A1": RuntimeError("down")})
    assert _job(source, db).run(as_of=AS_OF).status == "failed"


def test_empty_successful_fetch_fills_every_day_in_range(db, sql):
    account = _account("A1")
    campaigns = {"A1": [CampaignInfo("C1", "Camp", "ENABLED")]}
    source = FakeSource([account], campaigns, _rows("A1", "C1"))
    job = _job(source, db)
    job.run(as_of=AS_OF)

    source.rows = []  # the source now succeeds but returns nothing
    result = job.run(as_of=AS_OF + timedelta(days=3))

    assert result.status == "succeeded"
    filled = sql("SELECT metric_date FROM daily_metrics WHERE is_filled ORDER BY 1")
    # lookback of 3 days before 2026-01-24 is Jan 21..Jan 23
    assert [r["metric_date"] for r in filled] == [date(2026, 1, d) for d in (21, 22, 23)]
    child = sql(
        "SELECT rows_read, rows_upserted, rows_filled FROM job_runs "
        "WHERE account_id IS NOT NULL ORDER BY started_at DESC LIMIT 1"
    )[0]
    assert (child["rows_read"], child["rows_upserted"], child["rows_filled"]) == (0, 0, 3)


def test_status_change_sets_status_changed_on(db, sql):
    account = _account("A1")
    source = FakeSource(
        [account], {"A1": [CampaignInfo("C1", "Camp", "ENABLED")]}, _rows("A1", "C1")
    )
    job = _job(source, db)
    job.run(as_of=AS_OF)
    assert sql("SELECT status_changed_on FROM campaigns")[0]["status_changed_on"] is None

    source.campaigns = {"A1": [CampaignInfo("C1", "Camp", "PAUSED")]}
    job.run(as_of=AS_OF)

    row = sql("SELECT status, status_changed_on FROM campaigns")[0]
    assert row == {"status": "PAUSED", "status_changed_on": date(2026, 1, 20)}


def test_reenabled_campaign_is_only_filled_from_the_change_date(db, sql):
    account = _account("A1")
    source = FakeSource(
        [account], {"A1": [CampaignInfo("C1", "Camp", "PAUSED")]}, _rows("A1", "C1", days=10)
    )
    job = _job(source, db)
    job.run(as_of=date(2026, 1, 11))

    source.campaigns = {"A1": [CampaignInfo("C1", "Camp", "ENABLED")]}
    source.rows = []
    job.run(as_of=date(2026, 1, 15))  # range Jan 12..Jan 14; re-enabled on Jan 14

    filled = sql("SELECT metric_date FROM daily_metrics WHERE is_filled")
    assert [r["metric_date"] for r in filled] == [date(2026, 1, 14)]


def test_unknown_time_zone_fails_only_that_account(db, sql):
    bad = AccountInfo("A1", "Bad", "INR", "Mars/Olympus")
    good = _account("A2")
    source = FakeSource(
        [bad, good],
        {
            "A1": [CampaignInfo("C1", "Camp", "ENABLED")],
            "A2": [CampaignInfo("C2", "Camp", "ENABLED")],
        },
        _rows("A1", "C1") + _rows("A2", "C2"),
    )
    result = _job(source, db).run()
    assert result.status == "partial"
    statuses = {s.account: s.status for s in result.summaries}
    assert statuses == {"A1": "failed", "A2": "succeeded"}


def test_dirty_pairs_are_returned_for_new_and_revised_rows(db):
    account = _account("A1")
    source = FakeSource(
        [account], {"A1": [CampaignInfo("C1", "Camp", "ENABLED")]}, _rows("A1", "C1")
    )
    job = _job(source, db)
    first = job.run(as_of=AS_OF)
    assert sum(len(days) for days in first.dirty.values()) == 20

    again = job.run(as_of=AS_OF)
    assert again.dirty == {}

    source.rows[-1] = MetricRow("A1", "C1", source.rows[-1].metric_date, 1, 1, 1, Decimal(1), 0)
    revised = job.run(as_of=AS_OF)
    assert [days for days in revised.dirty.values()] == [{date(2026, 1, 20)}]

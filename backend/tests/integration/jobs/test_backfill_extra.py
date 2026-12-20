"""Backfill rules beyond the locked acceptance tests: range limit, notifications, dry-run safety."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from tests.helpers.mini import quick_seed

pytestmark = pytest.mark.integration

Sql = Callable[..., list[dict[str, Any]]]


def _clear_acc1_alerts(sql: Sql) -> None:
    acc = "(SELECT id FROM accounts WHERE external_id='ACC1')"
    sql(
        f"DELETE FROM notifications WHERE alert_id IN (SELECT id FROM alerts WHERE account_id = {acc})"
    )
    sql(
        f"DELETE FROM alert_events WHERE alert_id IN (SELECT id FROM alerts WHERE account_id = {acc})"
    )
    sql(
        "DELETE FROM anomalies WHERE campaign_id IN "
        f"(SELECT id FROM campaigns WHERE account_id = {acc})"
    )
    sql(f"DELETE FROM alerts WHERE account_id = {acc}")


def test_a_range_longer_than_400_days_is_refused(tmp_path: Any, cli: Any, sql: Sql) -> None:
    quick_seed(cli, tmp_path)
    before = sql("SELECT count(*) AS n FROM job_runs")[0]["n"]
    result = cli(
        "backfill", "--account", "ACC1", "--from", "2025-01-01", "--to", "2026-02-10", expect_exit=1
    )
    assert "RANGE_TOO_LONG" in result.output and "400" in result.output
    assert sql("SELECT count(*) AS n FROM job_runs")[0]["n"] == before


def test_a_backwards_range_is_refused(tmp_path: Any, cli: Any) -> None:
    quick_seed(cli, tmp_path)
    result = cli(
        "backfill", "--account", "ACC1", "--from", "2026-01-31", "--to", "2026-01-20", expect_exit=1
    )
    assert "INVALID_RANGE" in result.output


def test_an_unknown_account_is_refused(tmp_path: Any, cli: Any) -> None:
    quick_seed(cli, tmp_path)
    result = cli(
        "backfill", "--account", "NOPE", "--from", "2026-01-20", "--to", "2026-01-21", expect_exit=1
    )
    assert "ACCOUNT_NOT_FOUND" in result.output


def test_notify_sends_notifications_for_the_new_alerts(tmp_path: Any, cli: Any, sql: Sql) -> None:
    quick_seed(cli, tmp_path)
    cli("users", "add", "meera@example.com", "--password", "correct-horse-battery")
    cli("users", "link", "meera@example.com", "--account", "ACC1")
    _clear_acc1_alerts(sql)

    result = cli(
        "backfill", "--account", "ACC1", "--from", "2026-01-20", "--to", "2026-01-31", "--notify"
    )

    sent = sql(
        "SELECT count(*) AS n FROM notifications WHERE channel = 'in_app' AND status = 'sent'"
    )[0]["n"]
    assert sent > 0 and f"notifications sent: {sent}" in result.output
    parent = sql(
        "SELECT status, notifications_sent, details FROM job_runs WHERE job_type='backfill'"
    )
    assert parent[0]["status"] == "succeeded" and parent[0]["notifications_sent"] == sent
    assert parent[0]["details"]["notify"] is True


def test_a_dry_run_never_notifies_even_with_notify(tmp_path: Any, cli: Any, sql: Sql) -> None:
    quick_seed(cli, tmp_path)
    cli("users", "add", "meera@example.com", "--password", "correct-horse-battery")
    cli("users", "link", "meera@example.com", "--account", "ACC1")
    _clear_acc1_alerts(sql)
    result = cli(
        "backfill", "--account", "ACC1", "--from", "2026-01-20", "--to", "2026-01-31",
        "--dry-run", "--notify",
    )  # fmt: skip
    assert "none are sent in a dry run" in result.output
    assert sql("SELECT count(*) AS n FROM notifications")[0]["n"] == 0
    assert (
        sql(
            "SELECT count(*) AS n FROM alerts WHERE account_id = (SELECT id FROM accounts "
            "WHERE external_id='ACC1')"
        )[0]["n"]
        == 0
    )


def test_a_real_backfill_is_recorded_with_its_child_runs(tmp_path: Any, cli: Any, sql: Sql) -> None:
    quick_seed(cli, tmp_path)
    cli("backfill", "--account", "ACC1", "--from", "2026-01-24", "--to", "2026-01-26")
    parent = sql(
        "SELECT id, status, range_start, range_end FROM job_runs WHERE job_type='backfill'"
    )
    assert len(parent) == 1 and parent[0]["status"] == "succeeded"
    children = sql(
        "SELECT count(*) AS n FROM job_runs WHERE parent_run_id = :p AND job_type = 'detect'",
        p=parent[0]["id"],
    )
    assert children[0]["n"] == 3  # one detect run per day, in order


def test_backfill_twice_creates_no_duplicates(tmp_path: Any, cli: Any, sql: Sql) -> None:
    quick_seed(cli, tmp_path)
    cli("backfill", "--account", "ACC1", "--from", "2026-01-20", "--to", "2026-01-31")
    first = sql("SELECT count(*) AS a, (SELECT count(*) FROM alerts) AS b FROM anomalies")[0]
    cli("backfill", "--account", "ACC1", "--from", "2026-01-20", "--to", "2026-01-31")
    assert (
        sql("SELECT count(*) AS a, (SELECT count(*) FROM alerts) AS b FROM anomalies")[0] == first
    )

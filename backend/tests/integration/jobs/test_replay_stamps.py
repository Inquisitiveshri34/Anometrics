"""Issue #17: a replay stamps alerts, anomalies and events with the as-of date, not the wall clock."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

import pytest

from anometrics.core.timeutil import simulated_run_time
from tests.helpers.mini import prepare_mini

pytestmark = pytest.mark.integration


def test_simulated_run_time_is_0630_in_the_account_zone() -> None:
    assert simulated_run_time(date(2026, 1, 26), "UTC") == datetime(2026, 1, 26, 6, 30, tzinfo=UTC)
    assert simulated_run_time(date(2026, 1, 26), "Asia/Kolkata") == datetime(
        2026, 1, 26, 1, 0, tzinfo=UTC
    )


def test_replay_stamps_alert_history_with_the_as_of_day(tmp_path: Any, cli: Any, sql: Any) -> None:
    manifest = prepare_mini(tmp_path)
    cli("demo", "seed", "--manifest", manifest, "--until", "2026-01-28")
    tz = sql("SELECT time_zone FROM accounts WHERE external_id='ACC1'")[0]["time_zone"]
    alert = sql(
        "SELECT a.id, a.created_at, a.updated_at FROM alerts a "
        "JOIN campaigns c ON c.id = a.campaign_id "
        "WHERE c.external_id='C1' AND a.metric_date='2026-01-25'"
    )[0]
    scored = simulated_run_time(date(2026, 1, 26), tz)
    assert alert["created_at"] == scored

    events = sql(
        "SELECT event_type, created_at FROM alert_events WHERE alert_id = :a ORDER BY id",
        a=alert["id"],
    )
    assert events[0]["event_type"] == "created" and events[0]["created_at"] == scored
    # Every event of the replay happened on a simulated day between scoring and the last as-of day.
    for event in events:
        assert scored <= event["created_at"] <= simulated_run_time(date(2026, 1, 28), tz)
    anomalies = sql(
        "SELECT created_at FROM anomalies WHERE alert_id = :a ORDER BY created_at", a=alert["id"]
    )
    assert anomalies[0]["created_at"] == scored

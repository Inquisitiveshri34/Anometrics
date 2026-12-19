"""Email rules of the notify job: update on severity increase, nothing for retracted alerts."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from sqlalchemy import Engine

from anometrics.alerts.mailer import MemoryMailer, clear_memory_outbox, memory_outbox
from anometrics.jobs.notify import NotifyJob
from tests.helpers.mini import prepare_mini

pytestmark = pytest.mark.integration

Sql = Callable[..., list[dict[str, Any]]]


def _seed(tmp_path: Any, cli: Any, sql: Sql, monkeypatch: pytest.MonkeyPatch) -> uuid.UUID:
    from tests.helpers.db import reset_app_caches

    monkeypatch.setenv("MAIL_BACKEND", "memory")
    reset_app_caches()
    clear_memory_outbox()
    manifest = prepare_mini(tmp_path)
    cli("pipeline", "--source", "dataset", "--manifest", manifest, "--as-of", "2026-01-02")
    sql(
        "UPDATE detection_settings SET email_enabled = true, "
        "email_recipients = ARRAY['meera@example.com', 'second@example.com'] "
        "WHERE account_id = (SELECT id FROM accounts WHERE external_id='ACC1')"
    )
    cli("demo", "seed", "--manifest", manifest, "--until", "2026-01-26")
    rows = sql(
        "SELECT a.id FROM alerts a JOIN campaigns c ON c.id = a.campaign_id "
        "WHERE c.external_id='C1' AND a.metric_date='2026-01-25'"
    )
    return rows[0]["id"]


def _subjects() -> list[str]:
    return [m["subject"] for m in memory_outbox() if "Campaign X" in m["subject"]]


def test_one_email_per_recipient_and_none_on_repeat(
    tmp_path: Any, cli: Any, sql: Sql, db: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    alert_id = _seed(tmp_path, cli, sql, monkeypatch)
    sent = [m for m in memory_outbox() if m["subject"].startswith("[Critical] Campaign X: spend")]
    assert sorted(m["to"] for m in sent) == ["meera@example.com", "second@example.com"]
    NotifyJob(db, mailer=MemoryMailer()).run([alert_id])
    assert (
        len([m for m in memory_outbox() if m["subject"].startswith("[Critical] Campaign X")]) == 2
    )


def test_severity_increase_sends_an_update(
    tmp_path: Any, cli: Any, sql: Sql, db: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    alert_id = _seed(tmp_path, cli, sql, monkeypatch)
    # Pretend the first email went out when the alert was only a warning.
    sql(
        "UPDATE notifications SET alert_severity = 'warning' "
        "WHERE alert_id = :a AND channel = 'email'",
        a=alert_id,
    )
    clear_memory_outbox()
    NotifyJob(db, mailer=MemoryMailer()).run([alert_id])
    subjects = _subjects()
    assert subjects and all(s.startswith("Update: [Critical] Campaign X: spend") for s in subjects)


def test_retracted_alert_sends_no_email(
    tmp_path: Any, cli: Any, sql: Sql, db: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    alert_id = _seed(tmp_path, cli, sql, monkeypatch)
    sql("DELETE FROM notifications WHERE alert_id = :a AND channel = 'email'", a=alert_id)
    sql("UPDATE alerts SET status = 'retracted' WHERE id = :a", a=alert_id)
    clear_memory_outbox()
    NotifyJob(db, mailer=MemoryMailer()).run([alert_id])
    assert memory_outbox() == []


def test_muted_campaign_sends_no_email(
    tmp_path: Any, cli: Any, sql: Sql, db: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    alert_id = _seed(tmp_path, cli, sql, monkeypatch)
    sql("DELETE FROM notifications WHERE alert_id = :a AND channel = 'email'", a=alert_id)
    sql(
        "INSERT INTO campaign_mutes (campaign_id, starts_at, ends_at) "
        "SELECT campaign_id, now() - interval '1 hour', now() + interval '1 day' "
        "FROM alerts WHERE id = :a",
        a=alert_id,
    )
    clear_memory_outbox()
    NotifyJob(db, mailer=MemoryMailer()).run([alert_id])
    assert memory_outbox() == []
    statuses = sql(
        "SELECT status FROM notifications WHERE alert_id = :a AND channel='email'", a=alert_id
    )
    assert {r["status"] for r in statuses} == {"skipped_muted"}


def test_failed_email_is_counted_on_the_run(
    tmp_path: Any, cli: Any, sql: Sql, db: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    from anometrics.alerts.mailer import FailingMailer

    alert_id = _seed(tmp_path, cli, sql, monkeypatch)
    sql("DELETE FROM notifications WHERE alert_id = :a AND channel = 'email'", a=alert_id)
    result = NotifyJob(db, mailer=FailingMailer()).run([alert_id])
    assert result.status == "succeeded" and result.notifications_failed == 2
    row = sql("SELECT notifications_failed FROM job_runs WHERE id = :r", r=result.run_id)[0]
    assert row["notifications_failed"] == 2

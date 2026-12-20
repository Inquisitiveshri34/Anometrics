"""PR-20 acceptance tests: email notifications through the pipeline (memory and failing mailers)."""
from __future__ import annotations

import pytest

from tests.helpers.db import reset_app_caches
from tests.helpers.mini import prepare_mini

pytestmark = pytest.mark.integration


@pytest.fixture
def mailer(monkeypatch):
    def use(backend):
        monkeypatch.setenv("MAIL_BACKEND", backend)
        monkeypatch.setenv("MAIL_RETRY_BASE_SECONDS", "0")
        monkeypatch.setenv("APP_BASE_URL", "http://localhost:4200")
        reset_app_caches()
        from anometrics.alerts.mailer import clear_memory_outbox

        clear_memory_outbox()
    return use


def _prepare(tmp_path, cli, sql, *, email_enabled=True):
    manifest = prepare_mini(tmp_path)
    cli("pipeline", "--source", "dataset", "--manifest", manifest, "--as-of", "2026-01-02")
    sql("UPDATE detection_settings SET email_enabled = :on, email_recipients = ARRAY['meera@example.com'] "
        "WHERE account_id = (SELECT id FROM accounts WHERE external_id='ACC1')", on=email_enabled)
    return manifest


def test_critical_alert_is_emailed_once(tmp_path, cli, sql, mailer):
    mailer("memory")
    manifest = _prepare(tmp_path, cli, sql)
    cli("demo", "seed", "--manifest", manifest, "--until", "2026-01-26")
    from anometrics.alerts.mailer import memory_outbox

    spike = [m for m in memory_outbox() if m["subject"] == "[Critical] Campaign X: spend 3.5× normal"
             or m["subject"].startswith("[Critical] Campaign X: spend")]
    assert len(spike) == 1
    message = spike[0]
    assert message["to"] == "meera@example.com"
    assert "What to check" in message["text"] and "http://localhost:4200/alerts/" in message["text"]
    rows = sql("SELECT n.status, n.attempts FROM notifications n JOIN alerts a ON a.id = n.alert_id "
               "JOIN campaigns c ON c.id = a.campaign_id WHERE n.channel='email' "
               "AND c.external_id='C1' AND a.metric_date='2026-01-25'")
    assert rows == [{"status": "sent", "attempts": 1}]

    cli("pipeline", "--source", "dataset", "--manifest", manifest, "--as-of", "2026-01-26")
    assert len([m for m in memory_outbox() if m["subject"].startswith("[Critical] Campaign X: spend")]) == 1


def test_stored_headline_uses_the_templates(tmp_path, cli, sql, mailer):
    mailer("memory")
    manifest = _prepare(tmp_path, cli, sql)
    cli("demo", "seed", "--manifest", manifest, "--until", "2026-01-26")
    alert = sql("SELECT a.headline, a.what_to_check FROM alerts a JOIN campaigns c ON c.id = a.campaign_id "
                "WHERE c.external_id='C1' AND a.metric_date='2026-01-25'")[0]
    assert alert["headline"].startswith("Spend is ") and "the 14-day average for Campaign X" in alert["headline"]
    assert alert["what_to_check"].startswith("Check recent budget or bid changes")


def test_email_disabled_sends_nothing(tmp_path, cli, sql, mailer):
    mailer("memory")
    manifest = _prepare(tmp_path, cli, sql, email_enabled=False)
    cli("demo", "seed", "--manifest", manifest, "--until", "2026-01-26")
    from anometrics.alerts.mailer import memory_outbox

    assert memory_outbox() == []
    assert sql("SELECT count(*) AS n FROM notifications WHERE channel='email'")[0]["n"] == 0


def test_info_alerts_are_not_emailed(tmp_path, cli, sql, mailer):
    mailer("memory")
    manifest = _prepare(tmp_path, cli, sql)
    cli("demo", "seed", "--manifest", manifest, "--until", "2026-02-15")
    emailed = sql("SELECT DISTINCT a.severity FROM notifications n JOIN alerts a ON a.id = n.alert_id "
                  "WHERE n.channel='email'")
    assert {r["severity"] for r in emailed} <= {"warning", "critical"}


def test_failed_email_is_recorded_and_in_app_still_created(tmp_path, cli, sql, mailer):
    mailer("failing")
    manifest = _prepare(tmp_path, cli, sql)
    user = sql("INSERT INTO users (email, password_hash) VALUES ('meera@example.com', 'x') RETURNING id")[0]["id"]
    sql("INSERT INTO user_accounts (user_id, account_id) SELECT :u, id FROM accounts WHERE external_id='ACC1'", u=user)
    cli("demo", "seed", "--manifest", manifest, "--until", "2026-01-26", expect_exit=None)
    rows = sql("SELECT n.channel, n.status, n.attempts, n.last_error FROM notifications n JOIN alerts a ON a.id = n.alert_id "
               "JOIN campaigns c ON c.id = a.campaign_id WHERE c.external_id='C1' AND a.metric_date='2026-01-25'")
    email = [r for r in rows if r["channel"] == "email"]
    in_app = [r for r in rows if r["channel"] == "in_app"]
    assert email and email[0]["status"] == "failed" and email[0]["attempts"] == 3 and email[0]["last_error"]
    assert in_app and in_app[0]["status"] == "sent"

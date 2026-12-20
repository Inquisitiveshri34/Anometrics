"""DetectJob behaviour the CLI-level acceptance tests cannot script: locks, mutes, regrouping."""

from __future__ import annotations

import threading
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from anometrics.detect.types import (
    Anomaly,
    Direction,
    Method,
    Metric,
    Rule,
    Severity,
)
from anometrics.jobs.detect import DetectJob
from anometrics.jobs.locks import advisory_lock
from anometrics.repositories import alerts as alerts_repo
from anometrics.repositories import anomalies as anomalies_repo
from anometrics.repositories import jobs as jobs_repo
from anometrics.repositories.anomalies import CampaignRecord
from tests.helpers.datasets import daily_rows, write_dataset

pytestmark = pytest.mark.integration

START = date(2026, 1, 1)
SPIKE = date(2026, 1, 25)


def _spiky_manifest(tmp_path):
    rows = daily_rows(
        "ACC9", "C1", START, 30, name="Campaign R", overrides={SPIKE: {"spend": 3880.0 * 4}}
    )
    return write_dataset(tmp_path, rows, dataset_id="spiky")


def test_second_parallel_detect_is_skipped_locked(db, sql, cli, tmp_path, monkeypatch):
    manifest = _spiky_manifest(tmp_path)
    cli("pipeline", "--source", "dataset", "--manifest", manifest, "--as-of", "2026-01-24")

    started, release = threading.Event(), threading.Event()
    original = DetectJob._detect_campaign

    def slow(self, *args, **kwargs):
        started.set()
        assert release.wait(timeout=20)
        return original(self, *args, **kwargs)

    monkeypatch.setattr(DetectJob, "_detect_campaign", slow)
    outcome: dict[str, object] = {}
    first = threading.Thread(
        target=lambda: outcome.update(first=DetectJob(db).run(as_of=date(2026, 1, 26)))
    )
    first.start()
    try:
        assert started.wait(timeout=20)
        second = DetectJob(db).run(as_of=date(2026, 1, 26))
    finally:
        release.set()
        first.join(timeout=30)

    assert [s.status for s in second.summaries] == ["skipped_locked"]
    assert second.alert_ids == []
    assert outcome["first"].status == "succeeded"
    statuses = [
        r["status"]
        for r in sql("SELECT status FROM job_runs WHERE job_type='detect' ORDER BY started_at")
    ]
    assert "skipped_locked" in statuses and "succeeded" in statuses


def test_locked_account_does_not_block_the_next_run(db, sql, cli, tmp_path):
    manifest = _spiky_manifest(tmp_path)
    cli("pipeline", "--source", "dataset", "--manifest", manifest, "--as-of", "2026-01-24")
    account_id = sql("SELECT id FROM accounts")[0]["id"]
    with db.connect() as holder, advisory_lock(holder, "detect", account_id):
        locked = DetectJob(db).run(as_of=date(2026, 1, 26))
    assert locked.status == "partial" and sql("SELECT count(*) AS n FROM anomalies")[0]["n"] == 0
    freed = DetectJob(db).run(as_of=date(2026, 1, 26), account_external_id="ACC9")
    assert freed.status == "succeeded"


def test_muted_campaign_gets_muted_alerts_and_skipped_notifications(db, sql, cli, tmp_path):
    manifest = _spiky_manifest(tmp_path)
    cli("pipeline", "--source", "dataset", "--manifest", manifest, "--as-of", "2026-01-24")
    user = sql(
        "INSERT INTO users (email, password_hash) VALUES ('m@example.com', 'x') RETURNING id"
    )[0]["id"]
    sql("INSERT INTO user_accounts (user_id, account_id) SELECT :u, id FROM accounts", u=user)
    now = datetime.now(UTC)
    sql(
        "INSERT INTO campaign_mutes (campaign_id, starts_at, ends_at) "
        "SELECT id, :s, :e FROM campaigns",
        s=now - timedelta(hours=1),
        e=now + timedelta(days=1),
    )

    cli("pipeline", "--source", "dataset", "--manifest", manifest, "--as-of", "2026-01-26")

    alerts = sql("SELECT is_muted, severity FROM alerts WHERE metric_date = :d", d=SPIKE)
    assert len(alerts) == 1 and alerts[0]["is_muted"] is True
    # PR-18: stored but never delivered, recorded as skipped_muted.
    statuses = {row["status"] for row in sql("SELECT status FROM notifications")}
    assert statuses == {"skipped_muted"}


def test_expired_mute_does_not_silence_the_alert(db, sql, cli, tmp_path):
    manifest = _spiky_manifest(tmp_path)
    cli("pipeline", "--source", "dataset", "--manifest", manifest, "--as-of", "2026-01-24")
    user = sql(
        "INSERT INTO users (email, password_hash) VALUES ('m@example.com', 'x') RETURNING id"
    )[0]["id"]
    sql("INSERT INTO user_accounts (user_id, account_id) SELECT :u, id FROM accounts", u=user)
    now = datetime.now(UTC)
    sql(
        "INSERT INTO campaign_mutes (campaign_id, starts_at, ends_at) "
        "SELECT id, :s, :e FROM campaigns",
        s=now - timedelta(days=3),
        e=now - timedelta(days=1),
    )
    cli("pipeline", "--source", "dataset", "--manifest", manifest, "--as-of", "2026-01-26")
    assert (
        sql("SELECT is_muted FROM alerts WHERE metric_date = :d", d=SPIKE)[0]["is_muted"] is False
    )
    assert sql("SELECT count(*) AS n FROM notifications")[0]["n"] == 1


def test_unknown_account_is_a_handled_error(cli):
    result = cli("detect", "--account", "NOPE", expect_exit=1)
    assert "ACCOUNT_NOT_FOUND" in result.output


def _anomaly(metric: Metric, severity: Severity, day: date = SPIKE, observed: float = 100.0):
    return Anomaly(
        metric=metric,
        day=day,
        direction=Direction.SPIKE,
        rule=Rule.ZSCORE,
        method=Method.ZSCORE,
        observed=observed,
        baseline=10.0,
        spread=1.0,
        spread_effective=1.0,
        z_score=9.0,
        ratio=observed / 10.0,
        threshold=3.0,
        window_start=day - timedelta(days=14),
        window_end=day - timedelta(days=1),
        baseline_days=14,
        severity=severity,
    )


def test_alert_regrouping_events_and_notification_decisions(db, sql):
    account = sql(
        "INSERT INTO accounts (source, external_id, name, currency_code, time_zone) "
        "VALUES ('dataset', 'A', 'Acc', 'INR', 'Asia/Kolkata') RETURNING id"
    )[0]["id"]
    campaign_id = sql(
        "INSERT INTO campaigns (account_id, external_id, name, status, first_active_date) "
        "VALUES (:a, 'C', 'Campaign X', 'ENABLED', :d) RETURNING id",
        a=account,
        d=START,
    )[0]["id"]
    campaign = CampaignRecord(campaign_id, account, "Campaign X", "ENABLED", None, START)

    def events():
        return [r["event_type"] for r in sql("SELECT event_type FROM alert_events ORDER BY id")]

    def step(*anomalies: Anomaly, retract: tuple[Metric, ...] = ()):
        with Session(db) as session:
            run = jobs_repo.create_run(
                session, job_type="detect", trigger="manual", started_at=datetime.now(UTC)
            )
            changed = set()
            for anomaly in anomalies:
                stored = anomalies_repo.upsert_anomaly(session, campaign_id, anomaly, run)
                if stored.created or stored.reactivated:
                    changed.add(stored.id)
            for metric in retract:
                anomalies_repo.retract(session, campaign_id, metric, SPIKE, run)
            result = alerts_repo.sync_alert(
                session, campaign, SPIKE, changed_anomaly_ids=changed, muted_now=False
            )
            session.commit()
            return result

    # 1. a new alert
    first = step(_anomaly(Metric.CPC, Severity.WARNING))
    assert first.created and first.needs_notification and first.previous_severity is None
    assert events() == ["created"]

    # 2. nothing changed: no new events, nothing to notify
    again = step(_anomaly(Metric.CPC, Severity.WARNING))
    assert not again.created and not again.needs_notification
    assert events() == ["created"]

    # 3. a critical cost anomaly joins: added + severity increased, headline moves to cost
    up = step(_anomaly(Metric.CPC, Severity.WARNING), _anomaly(Metric.COST, Severity.CRITICAL))
    assert up.previous_severity is Severity.WARNING and up.severity is Severity.CRITICAL
    assert up.needs_notification
    assert events() == ["created", "anomaly_added", "severity_increased"]
    row = sql("SELECT severity, headline_metric, headline FROM alerts")[0]
    assert (row["severity"], row["headline_metric"]) == ("critical", "cost")
    assert "Campaign X" in row["headline"] and "25 Jan 2026" in row["headline"]
    assert sql("SELECT count(*) AS n FROM anomalies WHERE alert_id IS NOT NULL")[0]["n"] == 2

    # 4. severity falls back: the alert follows quietly, no notification
    down = step(_anomaly(Metric.COST, Severity.WARNING))
    assert down.severity is Severity.WARNING and not down.needs_notification
    assert events() == ["created", "anomaly_added", "severity_increased"]
    assert sql("SELECT severity FROM alerts")[0]["severity"] == "warning"

    # 5. every anomaly retracted: the alert is retracted once, with one event
    gone = step(retract=(Metric.COST, Metric.CPC))
    assert gone.retracted and not gone.needs_notification
    assert sql("SELECT status FROM alerts")[0]["status"] == "retracted"
    step(retract=(Metric.COST, Metric.CPC))
    assert events().count("retracted") == 1

    # 6. the anomaly comes back: the alert reopens and counts as new for notifying
    back = step(_anomaly(Metric.COST, Severity.WARNING))
    assert back.previous_severity is None and back.needs_notification
    assert sql("SELECT status FROM alerts")[0]["status"] == "open"
    assert events()[-2:] == ["status_changed", "anomaly_added"]
    assert sql("SELECT count(*) AS n FROM alerts")[0]["n"] == 1


def test_ratio_metrics_are_evidence_only_in_real_alerts(db, sql):
    """D26 / OD6: CPA and CVR never open an alert, raise its severity or notify on their own."""
    account = sql(
        "INSERT INTO accounts (source, external_id, name, currency_code, time_zone) "
        "VALUES ('dataset', 'A', 'Acc', 'INR', 'Asia/Kolkata') RETURNING id"
    )[0]["id"]
    campaign_id = sql(
        "INSERT INTO campaigns (account_id, external_id, name, status, first_active_date) "
        "VALUES (:a, 'C', 'Campaign X', 'ENABLED', :d) RETURNING id",
        a=account,
        d=START,
    )[0]["id"]
    campaign = CampaignRecord(campaign_id, account, "Campaign X", "ENABLED", None, START)

    def step(*anomalies: Anomaly, retract: tuple[Metric, ...] = ()):
        with Session(db) as session:
            run = jobs_repo.create_run(
                session, job_type="detect", trigger="manual", started_at=datetime.now(UTC)
            )
            changed = set()
            for anomaly in anomalies:
                stored = anomalies_repo.upsert_anomaly(session, campaign_id, anomaly, run)
                if stored.created or stored.reactivated:
                    changed.add(stored.id)
            for metric in retract:
                anomalies_repo.retract(session, campaign_id, metric, SPIKE, run)
            result = alerts_repo.sync_alert(
                session, campaign, SPIKE, changed_anomaly_ids=changed, muted_now=False
            )
            session.commit()
            return result

    # CPA-only day: the anomaly is stored, but there is no alert and nothing to notify
    alone = step(_anomaly(Metric.CPA, Severity.CRITICAL))
    assert alone.alert_id is None and not alone.created and not alone.needs_notification
    assert sql("SELECT count(*) AS n FROM alerts")[0]["n"] == 0
    assert sql("SELECT count(*) AS n FROM anomalies WHERE status = 'active'")[0]["n"] == 1

    # cost (warning) + the stored CPA (critical) on the same day: one alert showing both,
    # and the critical CPA does not raise its severity
    both = step(_anomaly(Metric.CPA, Severity.CRITICAL), _anomaly(Metric.COST, Severity.WARNING))
    assert both.created and both.severity is Severity.WARNING and both.needs_notification
    alert = sql("SELECT severity, headline_metric FROM alerts")[0]
    assert (alert["severity"], alert["headline_metric"]) == ("warning", "cost")
    assert sql("SELECT count(*) AS n FROM anomalies WHERE alert_id IS NOT NULL")[0]["n"] == 2

    # the anchor goes away: the alert is retracted and the CPA is detached again
    gone = step(_anomaly(Metric.CPA, Severity.CRITICAL), retract=(Metric.COST,))
    assert gone.retracted and not gone.needs_notification
    assert sql("SELECT status FROM alerts")[0]["status"] == "retracted"
    attached = sql("SELECT metric FROM anomalies WHERE alert_id IS NOT NULL AND status = 'active'")
    assert attached == []

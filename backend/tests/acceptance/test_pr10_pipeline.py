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

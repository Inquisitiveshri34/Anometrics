"""Orphaned anomalies and the retention dry run."""

from __future__ import annotations

import pytest

AS_OF = "2027-06-01"  # 730 days before is 2025-06-01


def _campaign(sql):
    acc = sql(
        "INSERT INTO accounts (source, external_id, name, currency_code, time_zone) "
        "VALUES ('dataset', 'RX', 'RX', 'INR', 'Asia/Kolkata') RETURNING id"
    )[0]["id"]
    return sql(
        "INSERT INTO campaigns (account_id, external_id, name, status) "
        "VALUES (:a, 'R1', 'R', 'ENABLED') RETURNING id",
        a=acc,
    )[0]["id"]


def _add_anomaly(sql, camp, day):
    """An anomaly with no alert."""
    sql(
        "INSERT INTO anomalies (campaign_id, metric_date, metric, direction, rule, method, "
        "observed, baseline, spread, spread_effective, z_score, threshold, window_start, "
        "window_end, baseline_days, severity) VALUES (:c, :d, 'cost', 'spike', 'zscore', "
        "'zscore', 1, 1, 1, 1, 4, 3.0, '2025-01-01', '2025-01-28', 28, 'warning')",
        c=camp,
        d=day,
    )


def _seed(sql):
    camp = _campaign(sql)
    for day in ("2025-05-31", "2025-06-02"):
        _add_anomaly(sql, camp, day)
    sql(
        "INSERT INTO alerts (account_id, campaign_id, metric_date, severity, headline_metric, "
        "headline, what_to_check) SELECT account_id, id, '2027-05-30', 'warning', 'cost', 'h', 'w' "
        "FROM campaigns WHERE id = :c",
        c=camp,
    )


@pytest.mark.integration
def test_orphaned_anomalies_follow_the_730_day_window(cli, sql):
    _seed(sql)
    cli("retention", "run", "--as-of", AS_OF)
    kept = [str(r["metric_date"]) for r in sql("SELECT metric_date FROM anomalies ORDER BY 1")]
    assert kept == ["2025-06-02"]
    assert [str(r["metric_date"]) for r in sql("SELECT metric_date FROM alerts")] == ["2027-05-30"]


@pytest.mark.integration
def test_dry_run_deletes_nothing_and_prints_the_counts(cli, sql):
    _seed(sql)
    sql(
        "INSERT INTO login_attempts (email, succeeded, attempted_at) "
        "VALUES ('x@example.com', false, '2027-01-01')"
    )
    result = cli("retention", "run", "--as-of", AS_OF, "--dry-run")
    assert "DRY RUN" in result.output
    lines = {
        line.split()[0]: int(line.split()[1])
        for line in result.output.splitlines()
        if "would be deleted" in line
    }
    assert lines["anomalies"] == 1 and lines["login_attempts"] == 1
    assert sql("SELECT count(*) AS n FROM anomalies")[0]["n"] == 2
    assert sql("SELECT count(*) AS n FROM login_attempts")[0]["n"] == 1
    assert sql("SELECT count(*) AS n FROM job_runs WHERE job_type='retention'")[0]["n"] == 0


@pytest.mark.integration
def test_downgrade_removes_retention_runs_first_and_upgrade_restores(
    db, migrated_db_url, sql, capsys
):
    """The 0006 downgrade deletes 'retention' rows (and says so), then the old CHECK holds."""
    from alembic import command
    from sqlalchemy.exc import IntegrityError

    from tests.helpers.db import alembic_config

    config = alembic_config(migrated_db_url)
    sql(
        "INSERT INTO job_runs (job_type, trigger, status, started_at) VALUES "
        "('retention','manual','succeeded', now()), ('ingest','manual','succeeded', now())"
    )
    try:
        command.downgrade(config, "20270115_0005_alerts")
        assert "deleted 1 'retention' row(s)" in capsys.readouterr().out
        assert [r["job_type"] for r in sql("SELECT job_type FROM job_runs")] == ["ingest"]
        with pytest.raises(IntegrityError):
            sql(
                "INSERT INTO job_runs (job_type, trigger, status, started_at) "
                "VALUES ('retention','manual','succeeded', now())"
            )
    finally:
        command.upgrade(config, "head")
    sql(
        "INSERT INTO job_runs (job_type, trigger, status, started_at) "
        "VALUES ('retention','manual','succeeded', now())"
    )
    assert sql("SELECT count(*) AS n FROM job_runs WHERE job_type='retention'")[0]["n"] == 1

"""PR-04 acceptance tests: schema, constraints, delete behaviour, calculated view, migrations."""
from __future__ import annotations

from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError

pytestmark = pytest.mark.integration

EXPECTED_TABLES = {
    "users", "refresh_tokens", "login_attempts", "accounts", "user_accounts",
    "detection_settings", "settings_history", "campaigns", "daily_metrics", "job_runs",
}


def _account(sql, external_id="ACC1"):
    return sql(
        "INSERT INTO accounts (source, external_id, name, currency_code, time_zone) "
        "VALUES ('dataset', :e, 'Test account', 'INR', 'Asia/Kolkata') RETURNING id",
        e=external_id,
    )[0]["id"]


def _campaign(sql, account_id, external_id="C1", status="ENABLED"):
    return sql(
        "INSERT INTO campaigns (account_id, external_id, name, status) "
        "VALUES (:a, :e, 'Campaign X', :s) RETURNING id",
        a=account_id, e=external_id, s=status,
    )[0]["id"]


def _metric(sql, campaign_id, day="2026-12-16", impressions=1000, clicks=40,
            cost_micros=400_000_000, conversions=4, value_micros=2_000_000_000):
    sql(
        "INSERT INTO daily_metrics (campaign_id, metric_date, impressions, clicks, cost_micros, "
        "conversions, conversion_value_micros) VALUES (:c, :d, :i, :k, :m, :v, :w)",
        c=campaign_id, d=day, i=impressions, k=clicks, m=cost_micros, v=conversions, w=value_micros,
    )


def test_expected_tables_exist(sql):
    names = {r["tablename"] for r in sql("SELECT tablename FROM pg_tables WHERE schemaname='public'")}
    assert EXPECTED_TABLES <= names


def test_calculated_view_exists(sql):
    views = {r["viewname"] for r in sql("SELECT viewname FROM pg_views WHERE schemaname='public'")}
    assert "v_campaign_daily" in views


def test_view_computes_ratios_from_counts(sql):
    camp = _campaign(sql, _account(sql))
    _metric(sql, camp)
    row = sql("SELECT * FROM v_campaign_daily WHERE campaign_id = :c", c=camp)[0]
    assert Decimal(str(row["cost"])) == Decimal("400")
    assert float(row["ctr"]) == pytest.approx(0.04)
    assert float(row["cpc"]) == pytest.approx(10.0)
    assert float(row["cvr"]) == pytest.approx(0.1)
    assert float(row["cpa"]) == pytest.approx(100.0)
    assert float(row["roas"]) == pytest.approx(5.0)
    assert row["is_filled"] is False


def test_view_returns_null_on_division_by_zero(sql):
    camp = _campaign(sql, _account(sql))
    _metric(sql, camp, impressions=0, clicks=0, cost_micros=0, conversions=0, value_micros=0)
    row = sql("SELECT ctr, cpc, cvr, cpa, roas FROM v_campaign_daily WHERE campaign_id = :c", c=camp)[0]
    assert all(value is None for value in row.values())


def test_daily_metrics_defaults(sql):
    camp = _campaign(sql, _account(sql))
    _metric(sql, camp)
    row = sql("SELECT is_filled, revision, ingested_at, updated_at FROM daily_metrics")[0]
    assert row["is_filled"] is False and row["revision"] == 0
    assert row["ingested_at"] is not None and row["updated_at"] is not None


def test_negative_counts_are_rejected(sql):
    camp = _campaign(sql, _account(sql))
    with pytest.raises(IntegrityError):
        _metric(sql, camp, clicks=-1)


def test_duplicate_campaign_day_is_rejected(sql):
    camp = _campaign(sql, _account(sql))
    _metric(sql, camp)
    with pytest.raises(IntegrityError):
        _metric(sql, camp)


def test_unknown_campaign_status_is_rejected(sql):
    with pytest.raises(IntegrityError):
        _campaign(sql, _account(sql), status="RUNNING")


def test_detection_settings_defaults(sql):
    acc = _account(sql)
    sql("INSERT INTO detection_settings (account_id) VALUES (:a)", a=acc)
    row = sql("SELECT * FROM detection_settings WHERE account_id = :a", a=acc)[0]
    assert row["method"] == "zscore"
    assert row["window_days"] == 14
    assert float(row["threshold"]) == pytest.approx(3.5)
    assert row["min_history_days"] == 7
    assert row["lookback_days"] == 3
    assert row["conversion_lag_days"] == 2
    assert row["email_min_severity"] == "warning"
    assert row["in_app_enabled"] is True and row["email_enabled"] is True


def test_detection_settings_threshold_out_of_range_is_rejected(sql):
    acc = _account(sql)
    with pytest.raises(IntegrityError):
        sql("INSERT INTO detection_settings (account_id, threshold) VALUES (:a, 9.0)", a=acc)


def test_campaign_with_metrics_cannot_be_deleted(sql):
    camp = _campaign(sql, _account(sql))
    _metric(sql, camp)
    with pytest.raises(IntegrityError):
        sql("DELETE FROM campaigns WHERE id = :c", c=camp)


def test_deleting_user_cascades_to_links(sql):
    acc = _account(sql)
    user = sql("INSERT INTO users (email, password_hash) VALUES ('meera@example.com', 'x') RETURNING id")[0]["id"]
    sql("INSERT INTO user_accounts (user_id, account_id) VALUES (:u, :a)", u=user, a=acc)
    sql("DELETE FROM users WHERE id = :u", u=user)
    assert sql("SELECT count(*) AS n FROM user_accounts")[0]["n"] == 0


def test_email_is_unique_case_insensitively(sql):
    sql("INSERT INTO users (email, password_hash) VALUES ('meera@example.com', 'x')")
    with pytest.raises(IntegrityError):
        sql("INSERT INTO users (email, password_hash) VALUES ('MEERA@example.com', 'x')")


def test_job_run_status_is_checked(sql):
    with pytest.raises(IntegrityError):
        sql("INSERT INTO job_runs (job_type, status, started_at) VALUES ('ingest', 'exploded', now())")


def test_migrations_downgrade_and_upgrade(migrated_db_url):
    from alembic import command

    from tests.helpers.db import alembic_config

    cfg = alembic_config(migrated_db_url)
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")


def test_cli_db_upgrade_is_idempotent(cli):
    cli("db", "upgrade")
    cli("db", "upgrade")

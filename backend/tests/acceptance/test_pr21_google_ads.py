"""PR-21 acceptance tests: Google Ads source through the CLI with a scripted fake; pure helpers."""
from __future__ import annotations

import json
import random
from datetime import date
from types import SimpleNamespace

import pytest

from tests.helpers.db import reset_app_caches

CUSTOMER = "1234567890"
OTHER = "2222222222"


def _script(errors=None, *, manager=False, extra_customer=False):
    customers = {CUSTOMER: {"descriptive_name": "Test Client", "currency_code": "INR",
                            "time_zone": "Asia/Kolkata", "test_account": True, "manager": manager}}
    campaigns = {CUSTOMER: [{"id": 111, "name": "Brand", "status": "ENABLED", "advertising_channel_type": "SEARCH"}]}
    metrics = {CUSTOMER: [{"campaign_id": 111, "date": "2026-01-02", "impressions": 100, "clicks": 10,
                           "cost_micros": 5_000_000, "conversions": 1.0, "conversions_value": 200.0}]}
    if extra_customer:
        customers[OTHER] = {**customers[CUSTOMER], "descriptive_name": "Second Client"}
        campaigns[OTHER] = [{"id": 222, "name": "Generic", "status": "ENABLED", "advertising_channel_type": "SEARCH"}]
        metrics[OTHER] = [{**metrics[CUSTOMER][0], "campaign_id": 222}]
    return {"customers": customers, "campaigns": campaigns, "metrics": metrics, "errors": errors or {}}


@pytest.fixture
def fake(tmp_path, monkeypatch):
    def use(script):
        path = tmp_path / "fake.json"
        path.write_text(json.dumps(script))
        monkeypatch.setenv("ANOMETRICS_GOOGLE_ADS_FAKE", str(path))
        monkeypatch.setenv("ANOMETRICS_BACKOFF_BASE_SECONDS", "0")
        monkeypatch.setenv("GOOGLE_ADS_REFRESH_TOKEN", "secret-token-value-123")
        reset_app_caches()
    return use


def _children(sql):
    return sql("SELECT a.external_id, j.status, j.error_code, j.error_message FROM job_runs j "
               "JOIN accounts a ON a.id = j.account_id WHERE j.job_type='ingest' ORDER BY a.external_id")


@pytest.mark.integration
def test_accounts_add_reads_metadata(fake, cli, sql):
    fake(_script())
    cli("accounts", "add", "--google-ads", CUSTOMER)
    row = sql("SELECT source, external_id, name, currency_code, time_zone FROM accounts")[0]
    assert row == {"source": "google_ads", "external_id": CUSTOMER, "name": "Test Client",
                   "currency_code": "INR", "time_zone": "Asia/Kolkata"}


@pytest.mark.integration
def test_manager_accounts_are_rejected(fake, cli, sql):
    fake(_script(manager=True))
    result = cli("accounts", "add", "--google-ads", CUSTOMER, expect_exit=1)
    assert "manager" in result.output.lower()
    assert sql("SELECT count(*) AS n FROM accounts")[0]["n"] == 0


@pytest.mark.integration
def test_inaccessible_customer(fake, cli):
    fake(_script(errors={CUSTOMER: {"search": ["AUTHORIZATION_ERROR"]}}))
    result = cli("accounts", "add", "--google-ads", CUSTOMER, expect_exit=1)
    assert "ACCOUNT_NOT_ACCESSIBLE" in result.output


@pytest.mark.integration
def test_ingest_maps_rows_and_gap_fills(fake, cli, sql):
    fake(_script())
    cli("accounts", "add", "--google-ads", CUSTOMER)
    cli("ingest", "--source", "google_ads", "--as-of", "2026-01-04")
    rows = {r["metric_date"]: r for r in sql(
        "SELECT metric_date, impressions, clicks, cost_micros, conversions, conversion_value_micros, is_filled "
        "FROM daily_metrics ORDER BY metric_date")}
    real = rows[date(2026, 1, 2)]
    assert (real["impressions"], real["clicks"], real["cost_micros"]) == (100, 10, 5_000_000)
    assert float(real["conversions"]) == 1.0 and real["conversion_value_micros"] == 200_000_000
    assert real["is_filled"] is False
    assert rows[date(2026, 1, 3)]["is_filled"] is True
    assert date(2026, 1, 1) not in rows               # before first activity: never filled


@pytest.mark.integration
def test_rate_limits_are_retried(fake, cli, sql):
    fake(_script(errors={CUSTOMER: {"search_stream": ["RESOURCE_TEMPORARILY_EXHAUSTED",
                                                      "RESOURCE_TEMPORARILY_EXHAUSTED"]}}))
    cli("accounts", "add", "--google-ads", CUSTOMER)
    cli("ingest", "--source", "google_ads", "--as-of", "2026-01-04")
    assert _children(sql)[0]["status"] == "succeeded"


@pytest.mark.integration
def test_quota_exhaustion_stops_only_that_account(fake, cli, sql):
    fake(_script(errors={CUSTOMER: {"search_stream": ["RESOURCE_EXHAUSTED"]}}, extra_customer=True))
    cli("accounts", "add", "--google-ads", CUSTOMER)
    cli("accounts", "add", "--google-ads", OTHER)
    cli("ingest", "--source", "google_ads", "--as-of", "2026-01-04", expect_exit=1)
    children = {c["external_id"]: c for c in _children(sql)}
    assert children[CUSTOMER]["status"] == "partial" and children[CUSTOMER]["error_code"] == "QUOTA_EXHAUSTED"
    assert children[OTHER]["status"] == "succeeded"
    parent = sql("SELECT status FROM job_runs WHERE job_type='ingest' AND account_id IS NULL")[0]
    assert parent["status"] == "partial"


@pytest.mark.integration
def test_auth_failure_is_reported_without_leaking_secrets(fake, cli, sql):
    fake(_script(errors={CUSTOMER: {"search_stream": ["AUTHENTICATION_ERROR"]}}))
    cli("accounts", "add", "--google-ads", CUSTOMER)
    result = cli("ingest", "--source", "google_ads", "--as-of", "2026-01-04", expect_exit=1)
    child = _children(sql)[0]
    assert child["status"] == "failed" and child["error_code"] == "AUTH_FAILED"
    assert "secret-token-value-123" not in result.output
    assert "secret-token-value-123" not in (child["error_message"] or "")
    assert sql("SELECT count(*) AS n FROM daily_metrics WHERE is_filled")[0]["n"] == 0


@pytest.mark.integration
def test_mid_stream_failure_retries_whole_query_without_duplicates(fake, cli, sql):
    fake(_script(errors={CUSTOMER: {"search_stream": ["UNAVAILABLE_MID_STREAM"]}}))
    cli("accounts", "add", "--google-ads", CUSTOMER)
    cli("ingest", "--source", "google_ads", "--as-of", "2026-01-04")
    assert sql("SELECT count(*) AS n FROM daily_metrics WHERE metric_date='2026-01-02'")[0]["n"] == 1
    assert _children(sql)[0]["status"] == "succeeded"


def test_daily_metrics_query_text():
    from anometrics.sources.gaql import daily_metrics_query

    query = daily_metrics_query(date(2026, 1, 1), date(2026, 1, 3))
    assert "FROM campaign" in query
    assert "segments.date BETWEEN '2026-01-01' AND '2026-01-03'" in query
    assert "campaign.status != 'REMOVED'" in query
    for field in ("metrics.impressions", "metrics.clicks", "metrics.cost_micros", "metrics.conversions",
                  "metrics.conversions_value", "campaign.id", "segments.date"):
        assert field in query


def test_metric_row_mapping():
    from anometrics.sources.google_ads import map_metric_row

    row = SimpleNamespace(
        campaign=SimpleNamespace(id=111),
        segments=SimpleNamespace(date="2026-01-02"),
        metrics=SimpleNamespace(impressions=100, clicks=10, cost_micros=5_000_000,
                                conversions=1.25, conversions_value=200.5),
    )
    mapped = map_metric_row(row, CUSTOMER)
    assert mapped.account_external_id == CUSTOMER and mapped.campaign_external_id == "111"
    assert mapped.metric_date == date(2026, 1, 2)
    assert mapped.cost_micros == 5_000_000 and mapped.conversion_value_micros == 200_500_000
    assert str(mapped.conversions) == "1.2500"


def test_backoff_delays_with_jitter_and_server_hint():
    from anometrics.sources.backoff import BackoffPolicy

    policy = BackoffPolicy(base=2.0, rng=random.Random(1))
    for attempt, nominal in ((1, 2.0), (2, 4.0), (3, 8.0), (4, 16.0)):
        delay = policy.delay_for(attempt)
        assert nominal * 0.75 <= delay <= nominal * 1.25
    assert policy.delay_for(1, server_retry_delay=30.0) >= 30.0


def test_backoff_gives_up_after_max_attempts():
    from anometrics.sources.backoff import BackoffPolicy
    from anometrics.sources.google_ads_errors import Decision

    sleeps: list[float] = []
    policy = BackoffPolicy(base=0.0, max_attempts=5, sleeper=sleeps.append)
    calls = {"n": 0}

    def always_fails():
        calls["n"] += 1
        raise RuntimeError("busy")

    with pytest.raises(RuntimeError):
        policy.call(always_fails, lambda exc: Decision("retry"))
    assert calls["n"] == 5 and len(sleeps) == 4


@pytest.mark.parametrize(("kind", "action", "code"), [
    ("RESOURCE_TEMPORARILY_EXHAUSTED", "retry", None),
    ("UNAVAILABLE", "retry", None),
    ("RESOURCE_EXHAUSTED", "stop_account", "QUOTA_EXHAUSTED"),
    ("AUTHENTICATION_ERROR", "stop_account", "AUTH_FAILED"),
    ("AUTHORIZATION_ERROR", "stop_account", "ACCOUNT_NOT_ACCESSIBLE"),
    ("QUERY_ERROR", "stop_account", "QUERY_ERROR"),
    ("UNSUPPORTED_VERSION", "stop_run", "API_VERSION_UNSUPPORTED"),
])
def test_error_classification(kind, action, code):
    from anometrics.sources.google_ads_errors import classify

    decision = classify(kind)
    assert decision.action == action and decision.code == code


def test_fake_is_refused_in_cloud(monkeypatch, tmp_path):
    path = tmp_path / "fake.json"
    path.write_text(json.dumps(_script()))
    monkeypatch.setenv("ANOMETRICS_GOOGLE_ADS_FAKE", str(path))
    monkeypatch.setenv("ANOMETRICS_ENV", "cloud")
    monkeypatch.setenv("JWT_SIGNING_KEY", "x" * 48)          # so settings load; the fake must be refused
    reset_app_caches()
    from anometrics.core.config import get_settings
    from anometrics.sources.google_ads import GoogleAdsSource

    settings = get_settings()
    with pytest.raises(Exception, match="(?i)fake"):
        GoogleAdsSource(settings)
    monkeypatch.setenv("ANOMETRICS_ENV", "ci")
    reset_app_caches()

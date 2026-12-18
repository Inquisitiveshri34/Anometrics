# PR-21 — Google Ads API source with retries and an offline fake

| Field | Value |
| --- | --- |
| Milestone | M6 Google Ads and operations |
| Branch | `sources/google-ads` |
| Backlog | AN-080 – AN-084 |
| Stories / requirements | US-04, US-05; FR-01 – FR-03, FR-17, FR-23 |
| Depends on | PR-06 (best after PR-17) |
| Size | M |

## 1. Goal

Read account metadata, campaigns and daily metrics from the Google Ads API **read-only**, with OAuth2 (no developer token), streaming, retries with backoff, quota and auth handling — all testable offline through a scripted fake, plus one manual smoke test against the real test account.

## 2. Context

Read `docs/data/google-ads-integration.md` completely (access model after the 2026 developer-token sunset, GAQL, field mapping, error table, backoff schedule). Check the current Google Ads API release notes and the `google-ads` Python library changelog before pinning versions.

## 3. Files

**Add**

| File | Responsibility |
| --- | --- |
| `backend/anometrics/sources/gaql.py` | `CUSTOMER_QUERY`, `CAMPAIGNS_QUERY`, `daily_metrics_query(start: date, end: date) -> str` (integration doc §5) |
| `backend/anometrics/sources/backoff.py` | `BackoffPolicy` — **§4.1** |
| `backend/anometrics/sources/google_ads_errors.py` | `Decision`, `classify(kind: str) -> Decision`, `error_kind(exc) -> str` — **§4.2** |
| `backend/anometrics/sources/google_ads.py` | `GoogleAdsSource` implementing `SourceAdapter`; `map_metric_row(row, account_external_id) -> MetricRow`; builds the client with `GoogleAdsClient.load_from_env(version=settings.google_ads_api_version)` **without a developer token**; uses `search_stream` for metrics (materialised per attempt, whole query retried) and `search` for metadata; rejects manager accounts; `earliest_date()` returns `None` |
| `backend/anometrics/sources/google_ads_fake.py` | `FakeGoogleAdsService` driven by a JSON script (§4.3); used only when `ANOMETRICS_GOOGLE_ADS_FAKE` is set; `GoogleAdsSource(settings)` raises `AnometricsError("ANOMETRICS_GOOGLE_ADS_FAKE is not allowed in cloud")` when `ANOMETRICS_ENV=cloud` |
| `backend/tests/fixtures/google_ads/` | Fake scripts used by your additional tests |
| `backend/tests/acceptance/test_pr21_google_ads.py` | **Locked, §5.1** |
| `backend/tests/unit/sources/test_google_ads_more.py` | Your tests (§5.2) |
| `scripts/verify/pr-21.sh` | **Exact, §6** |

**Modify**

| File | Change |
| --- | --- |
| `backend/pyproject.toml` | `google-ads` pinned to the version supporting the pinned API version |
| `backend/anometrics/core/config.py` | `google_ads_api_version` (env `ANOMETRICS_GOOGLE_ADS_API_VERSION`, default `v26`), `google_ads_fake` (env `ANOMETRICS_GOOGLE_ADS_FAKE`), `backoff_base_seconds` (env `ANOMETRICS_BACKOFF_BASE_SECONDS`, default 2) |
| `backend/anometrics/cli.py` | Sub-app `accounts` with `add --google-ads CUSTOMER_ID` (creates the account with `source='google_ads'`, name, currency, time zone; exit 1 with `ACCOUNT_NOT_ACCESSIBLE`, `MANAGER_ACCOUNT` or `AUTH_FAILED` messages); `ingest --source google_ads [--account CUSTOMER_ID]` runs for active `google_ads` accounts; `pipeline --source google_ads|all` |
| `backend/anometrics/jobs/ingest.py` | Use the decision from `classify`: retry inside the adapter; `stop_account` → child status `partial` for `QUOTA_EXHAUSTED`, `failed` otherwise, with `error_code`; `stop_run` → parent `failed` |
| `.env.example` | `GOOGLE_ADS_CLIENT_ID`, `GOOGLE_ADS_CLIENT_SECRET`, `GOOGLE_ADS_REFRESH_TOKEN`, `GOOGLE_ADS_LOGIN_CUSTOMER_ID`, `GOOGLE_ADS_USE_PROTO_PLUS=true`, `ANOMETRICS_GOOGLE_ADS_API_VERSION=v26` |
| `docs/data/google-ads-integration.md` | "Checked on" date, library version |
| `CHANGELOG.md` | Unreleased: "Google Ads API source (read-only) with retries and offline fake" |

## 4. Interfaces and fake format (exact)

### 4.1 Backoff

```python
class BackoffPolicy:
    def __init__(self, base: float, factor: float = 2.0, max_attempts: int = 5, jitter: float = 0.25,
                 sleeper: Callable[[float], None] = time.sleep, rng: random.Random | None = None) -> None: ...
    def delay_for(self, attempt: int, server_retry_delay: float | None = None) -> float:
        """attempt starts at 1. base * factor**(attempt-1), multiplied by a uniform factor in
        [1 - jitter, 1 + jitter]; never less than server_retry_delay when given."""
    def call(self, fn: Callable[[], T], classify: Callable[[Exception], Decision]) -> T:
        """Run fn; on a 'retry' decision sleep delay_for(attempt) and try again, up to max_attempts
        attempts in total; then raise. Other decisions re-raise immediately."""
```

### 4.2 Errors

```python
@dataclass(frozen=True)
class Decision:
    action: Literal["retry", "stop_account", "stop_run"]
    code: str | None = None

def classify(kind: str) -> Decision: ...
```

| `kind` | Decision |
| --- | --- |
| `RESOURCE_TEMPORARILY_EXHAUSTED`, `UNAVAILABLE`, `DEADLINE_EXCEEDED`, `INTERNAL` | `retry` |
| `RESOURCE_EXHAUSTED` | `stop_account`, `QUOTA_EXHAUSTED` |
| `AUTHENTICATION_ERROR` | `stop_account`, `AUTH_FAILED` |
| `AUTHORIZATION_ERROR` | `stop_account`, `ACCOUNT_NOT_ACCESSIBLE` |
| `QUERY_ERROR` | `stop_account`, `QUERY_ERROR` |
| `UNSUPPORTED_VERSION` | `stop_run`, `API_VERSION_UNSUPPORTED` |
| anything else | `stop_account`, `SOURCE_ERROR` |

`error_kind(exc)` maps real library exceptions (and the fake's `FakeGoogleAdsError.kind`) to these strings; when retries are exhausted the code is `RATE_LIMITED`.

### 4.3 Fake script (`ANOMETRICS_GOOGLE_ADS_FAKE=/path/script.json`)

```json
{
  "customers": {
    "1234567890": {"descriptive_name": "Test Client", "currency_code": "INR",
                   "time_zone": "Asia/Kolkata", "test_account": true, "manager": false}
  },
  "campaigns": {
    "1234567890": [{"id": 111, "name": "Brand", "status": "ENABLED", "advertising_channel_type": "SEARCH"}]
  },
  "metrics": {
    "1234567890": [{"campaign_id": 111, "date": "2026-01-02", "impressions": 100, "clicks": 10,
                    "cost_micros": 5000000, "conversions": 1.0, "conversions_value": 200.0}]
  },
  "errors": {
    "1234567890": {"search_stream": ["RESOURCE_TEMPORARILY_EXHAUSTED"], "search": []}
  }
}
```

- `errors[customer][method]` is consumed in order, one entry per call; when empty, calls succeed.
- Special entry `"UNAVAILABLE_MID_STREAM"`: the call yields the first batch, then raises `UNAVAILABLE`.
- Metric rows are returned only when their `date` is inside the query's `BETWEEN` range.
- Objects returned mimic the library: `row.customer.*`, `row.campaign.*`, `row.segments.date`, `row.metrics.*`; streams yield batches with `.results`.

## 5. Tests

### 5.1 Locked acceptance tests — create exactly, never edit

`backend/tests/acceptance/test_pr21_google_ads.py`

```python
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
```

### 5.2 Additional tests you must write

- `error_kind` for real library exception shapes (build them with the library's own types or minimal stand-ins).
- `campaigns` sync from the API updates names/status; manager detection; `ingest --account` limits to one customer.
- Metadata `search` across more than one page reads every row (AC-05.4), using a fake that returns several pages.

## 6. Verify script — create exactly

`scripts/verify/pr-21.sh`

```bash
#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-21 verification =="

step "lint" make lint
step "all tests" make test
step "PR-21 locked tests" bash -c "cd backend && uv run pytest tests/acceptance/test_pr21_google_ads.py -q"
! grep -rn "developer_token" backend/anometrics/sources/google_ads.py && pass "no developer token in the adapter" || fail "remove developer_token usage"
! grep -rnE "\.(mutate|Mutate)[A-Za-z_]*\(" backend/anometrics && pass "no mutate calls anywhere" || fail "mutate call found"
grep -q "google-ads" backend/pyproject.toml && pass "google-ads dependency pinned" || fail "google-ads dependency missing"

if [ -f .env ] && grep -q "^GOOGLE_ADS_REFRESH_TOKEN=." .env && [ -n "${GOOGLE_ADS_TEST_CUSTOMER_ID:-}" ]; then
  info "real smoke test against the Google Ads test account $GOOGLE_ADS_TEST_CUSTOMER_ID"
  step "accounts add (real API)" bash -c "cd backend && uv run anometrics accounts add --google-ads $GOOGLE_ADS_TEST_CUSTOMER_ID || true"
  step "ingest (real API)" bash -c "cd backend && uv run anometrics ingest --source google_ads --account $GOOGLE_ADS_TEST_CUSTOMER_ID"
else
  info "skipping the real smoke test (set GOOGLE_ADS_* in .env and export GOOGLE_ADS_TEST_CUSTOMER_ID to run it)"
fi

echo "All PR-21 checks passed."
```

## 7. Manual checks before merge

| # | Check | Expected |
| --- | --- | --- |
| 1 | `bash scripts/verify/pr-21.sh` | All PASS |
| 2 | One-time setup from integration doc §3 done; `GOOGLE_ADS_TEST_CUSTOMER_ID=<id> bash scripts/verify/pr-21.sh` | Real smoke: account created, ingest `succeeded`, 0 metric rows (test accounts have no metrics), nothing gap-filled |
| 3 | Put an invalid refresh token in `.env`, run ingest | `AUTH_FAILED`, readable message, token not printed |
| 4 | Record date, API version and library version in the PR description | — |

## 8. PR description (paste)

> **PR-21 — Google Ads source.** Read-only adapter (OAuth2, no developer token, pinned API version), SearchStream with whole-query retry, backoff with jitter, error classification, quota/auth handling per account, scripted offline fake, `accounts add --google-ads`. Linked: AN-080–AN-084; closes AC-04.1–AC-04.3, AC-05.1–AC-05.4. Smoke test: <date, API version, library version, result>. Locked test changes: none.

# PR-11 — Accounts, KPI, campaign and series endpoints

| Field | Value |
| --- | --- |
| Milestone | M3 API |
| Branch | `api/dashboard-endpoints` |
| Backlog | AN-040, AN-041, AN-042 |
| Stories / requirements | US-20, US-21; FR-12, FR-13 |
| Depends on | PR-10 |
| Size | M |

## 1. Goal

Serve everything the overview and campaign pages need — accounts, KPI cards with period comparison, campaign table and daily series with the baseline band — in the documented shapes, with RFC 9457 errors and display formatting.

## 2. Context

Read `docs/architecture/api-design.md` §1–§6.4 and database-design §6.1. There is no authentication yet: a **temporary** scope dependency returns all accounts (replaced in PR-17).

## 3. Files

**Add**

| File | Responsibility |
| --- | --- |
| `backend/anometrics/core/formatting.py` | `format_money(value, currency) -> str`, `format_count(value) -> str`, `format_percent(ratio) -> str`, `format_change_pct(ratio) -> str`, `format_date(d) -> str` — rules in alert-message-spec §4; **exact examples in the locked tests** |
| `backend/anometrics/api/errors.py` | Exception handlers → `application/problem+json` with `type`, `title`, `status`, `detail`, `instance`, `code`, `request_id`, `errors` (list of `{field, message}` for 422, else `null`) |
| `backend/anometrics/api/pagination.py` | `Page[T]` (`items`, `page`, `page_size`, `total`); `page`/`page_size` dependency (default 25, max 100) |
| `backend/anometrics/api/deps.py` | `get_session` (request-scoped), `get_clock`, **temporary** `get_scope() -> list[UUID]` returning all account IDs (comment `TODO(PR-17)`; raises at startup if `ANOMETRICS_ENV=cloud`) |
| `backend/anometrics/api/schemas/__init__.py`, `common.py`, `accounts.py`, `kpis.py`, `campaigns.py`, `series.py` | Pydantic response models matching api-design §6.3–§6.4 (`extra="forbid"` on requests) |
| `backend/anometrics/api/routers/accounts.py` | `GET /accounts`, `GET /accounts/{account_id}`, `GET /accounts/{account_id}/kpis`, `GET /accounts/{account_id}/campaigns` |
| `backend/anometrics/api/routers/campaigns.py` | `GET /campaigns/{campaign_id}`, `GET /campaigns/{campaign_id}/series` |
| `backend/anometrics/services/__init__.py`, `services/dashboard.py` | KPI aggregation (sums in SQL, ratios from sums, previous period of equal length), campaign table, series + baseline band computed **with `anometrics.detect`** using the account's current settings |
| `backend/tests/acceptance/test_pr11_dashboard_api.py` | **Locked, §5.2** |
| `backend/tests/integration/api/__init__.py`, `test_dashboard_more.py` | Your tests (§5.3) |
| `scripts/verify/pr-11.sh` | **Exact content, §6** |

**Modify**

| File | Change |
| --- | --- |
| `backend/anometrics/main.py` | Register routers and error handlers; CORS for `APP_BASE_URL` |
| `backend/anometrics/core/config.py` | `app_base_url` (default `http://localhost:4200`) |
| `backend/anometrics/repositories/metrics.py` | KPI and campaign aggregation queries (database-design §6.1) |
| `backend/tests/conftest.py` | Append the `api` fixture — **exact, §5.1** |
| `backend/tests/helpers/mini.py` | Append `quick_seed` — **exact, §5.1** |
| `docs/architecture/api-design.md` | Any field adjustments |
| `CHANGELOG.md` | Unreleased: "Dashboard API: accounts, KPIs, campaigns, series" |

## 4. Behaviour details

- `GET /accounts` item: `id, name, source, currency_code, time_zone, open_alerts {critical, warning, info}, last_data_date` (max `metric_date`, or `null`). Paginated envelope.
- `GET /accounts/{id}/kpis?from&to`: defaults = last 7 complete days in the account's time zone. Response as api-design §6.3 with KPI keys in this order: `cost`, `clicks`, `conversions`, `cpa`, `ctr`. Each KPI: `key, label, value, value_display, previous, change_abs, change_pct, change_display, direction (up|down|flat), is_good`. Undefined values → `value: null`, `value_display: "—"`; `change_pct` null when previous is 0 or null.
- `GET /accounts/{id}/campaigns?from&to&status` items: `id, name, status, cost, cost_display, clicks, conversions, cpa, cpa_display, open_alerts, muted_until (null for now)`.
- `GET /campaigns/{id}/series?metric&from&to`: `metric` ∈ 8 metrics (else 422); max 400 days (else 422). For each day: `date, value, is_filled, baseline, band_low, band_high, anomaly`. Days with missing data are omitted. `baseline`/band are `null` when the baseline is a skip. `band = baseline ± threshold × spread_effective`. `anomaly` = `{alert_id, severity, direction, z_score}` for an **active** anomaly on that day and metric, else `null`.
- Unknown or out-of-scope IDs → 404 `NOT_FOUND`. Malformed UUID → 422.

## 5. Tests

### 5.1 Fixture and helper additions — append exactly

Append to `backend/tests/conftest.py`:

```python
# --- API client (added in PR-11; PR-17 adds authentication inside ApiClient) -----------------
from fastapi.testclient import TestClient as _TestClient  # noqa: E402


class ApiClient:
    """Thin wrapper that prefixes /api/v1. PR-17 makes it log in automatically."""

    def __init__(self, client: _TestClient) -> None:
        self.client = client

    def request(self, method: str, path: str, **kwargs: Any) -> Any:
        return self.client.request(method, "/api/v1" + path, **kwargs)

    def get(self, path: str, **kwargs: Any) -> Any:
        return self.request("GET", path, **kwargs)

    def post(self, path: str, **kwargs: Any) -> Any:
        return self.request("POST", path, **kwargs)

    def put(self, path: str, **kwargs: Any) -> Any:
        return self.request("PUT", path, **kwargs)

    def patch(self, path: str, **kwargs: Any) -> Any:
        return self.request("PATCH", path, **kwargs)

    def delete(self, path: str, **kwargs: Any) -> Any:
        return self.request("DELETE", path, **kwargs)


@pytest.fixture
def api(db: Engine) -> Iterator[ApiClient]:
    reset_app_caches()
    from anometrics.main import create_app

    with _TestClient(create_app()) as test_client:
        yield ApiClient(test_client)
```

Append to `backend/tests/helpers/mini.py`:

```python
def quick_seed(cli, tmp_path: Path) -> Path:
    """Load all of synthetic_mini and run detection only on the four planted dates (fast)."""
    manifest = prepare_mini(tmp_path)
    cli("pipeline", "--source", "dataset", "--manifest", manifest, "--as-of", "2026-02-15")
    for run_date in ("2026-01-26", "2026-01-31", "2026-02-05", "2026-02-10"):
        cli("detect", "--as-of", run_date)
    return manifest
```

### 5.2 Locked acceptance tests — create exactly, never edit

`backend/tests/acceptance/test_pr11_dashboard_api.py`

```python
"""PR-11 acceptance tests: accounts, KPIs, campaigns, series, errors, formatting."""
from __future__ import annotations

from datetime import date

import pytest

from tests.helpers.mini import quick_seed

pytestmark = pytest.mark.integration


@pytest.fixture
def seeded(tmp_path, cli, api):
    quick_seed(cli, tmp_path)
    return api


def _account(api, name):
    items = api.get("/accounts").json()["items"]
    return next(a for a in items if a["name"] == name)


def _campaign_id(sql, external_id):
    return str(sql("SELECT id FROM campaigns WHERE external_id = :e", e=external_id)[0]["id"])


def test_accounts_list(seeded):
    body = seeded.get("/accounts").json()
    assert body["total"] == 2 and body["page"] == 1
    names = sorted(a["name"] for a in body["items"])
    assert names == ["Client B Fitness", "Décor Store"]
    decor = _account(seeded, "Décor Store")
    assert decor["currency_code"] == "INR" and decor["time_zone"] == "Asia/Kolkata"
    assert decor["last_data_date"] == "2026-02-14"
    assert set(decor["open_alerts"]) == {"critical", "warning", "info"}
    assert decor["open_alerts"]["critical"] >= 2


def test_unknown_account_is_problem_404(seeded):
    response = seeded.get("/accounts/00000000-0000-0000-0000-000000000000")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["code"] == "NOT_FOUND" and body["status"] == 404 and body["request_id"]


def test_malformed_id_is_validation_problem(seeded):
    response = seeded.get("/accounts/not-a-uuid")
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "VALIDATION_FAILED" and isinstance(body["errors"], list) and body["errors"]


def test_kpis_match_sql_and_compare_previous_period(seeded, sql):
    account = _account(seeded, "Décor Store")
    body = seeded.get(f"/accounts/{account['id']}/kpis", params={"from": "2026-02-08", "to": "2026-02-14"}).json()
    assert body["previous_period"] == {"from": "2026-02-01", "to": "2026-02-07"}
    kpis = {k["key"]: k for k in body["kpis"]}
    assert list(kpis)[:4] == ["cost", "clicks", "conversions", "cpa"]

    def sums(start, end):
        return sql(
            "SELECT sum(cost) AS cost, sum(clicks) AS clicks, sum(conversions) AS conv FROM v_campaign_daily v "
            "JOIN accounts a ON a.id = v.account_id WHERE a.name='Décor Store' AND metric_date BETWEEN :s AND :e",
            s=start, e=end,
        )[0]

    cur, prev = sums("2026-02-08", "2026-02-14"), sums("2026-02-01", "2026-02-07")
    assert kpis["cost"]["value"] == pytest.approx(float(cur["cost"]), rel=1e-6)
    assert kpis["clicks"]["value"] == pytest.approx(float(cur["clicks"]))
    assert kpis["cpa"]["value"] == pytest.approx(float(cur["cost"]) / float(cur["conv"]), rel=1e-6)
    assert kpis["cost"]["previous"] == pytest.approx(float(prev["cost"]), rel=1e-6)
    expected_change = (float(cur["cost"]) - float(prev["cost"])) / float(prev["cost"])
    assert kpis["cost"]["change_pct"] == pytest.approx(expected_change, rel=1e-6)
    assert kpis["cost"]["value_display"].startswith("₹")
    assert kpis["cpa"]["is_good"] is (kpis["cpa"]["change_pct"] <= 0)


def test_kpis_without_conversions_show_dash(seeded):
    account = _account(seeded, "Décor Store")
    body = seeded.get(f"/accounts/{account['id']}/kpis", params={"from": "2025-01-01", "to": "2025-01-07"}).json()
    cpa = next(k for k in body["kpis"] if k["key"] == "cpa")
    assert cpa["value"] is None and cpa["value_display"] == "—"


def test_campaign_table(seeded):
    account = _account(seeded, "Décor Store")
    items = seeded.get(f"/accounts/{account['id']}/campaigns",
                       params={"from": "2026-02-08", "to": "2026-02-14"}).json()["items"]
    assert sorted(c["name"] for c in items) == ["Campaign X", "Search - Brand", "Search - Generic"]
    assert {"id", "name", "status", "cost", "cost_display", "clicks", "conversions", "cpa",
            "cpa_display", "open_alerts", "muted_until"} <= set(items[0])


def test_series_with_baseline_band_and_anomaly_marker(seeded, sql):
    campaign = _campaign_id(sql, "C1")
    body = seeded.get(f"/campaigns/{campaign}/series",
                      params={"metric": "cost", "from": "2026-01-01", "to": "2026-02-14"}).json()
    assert body["metric"] == "cost" and body["currency_code"] == "INR"
    points = {p["date"]: p for p in body["points"]}
    assert len(points) == 45
    assert points["2026-01-02"]["baseline"] is None
    normal = points["2026-01-20"]
    assert normal["baseline"] is not None
    assert normal["band_low"] < normal["baseline"] < normal["band_high"]
    assert normal["anomaly"] is None
    spike = points["2026-01-25"]
    assert spike["anomaly"]["severity"] == "critical"
    assert spike["anomaly"]["direction"] == "spike"
    assert spike["anomaly"]["alert_id"]
    assert spike["value"] > spike["band_high"]


def test_series_rejects_unknown_metric_and_long_ranges(seeded, sql):
    campaign = _campaign_id(sql, "C1")
    assert seeded.get(f"/campaigns/{campaign}/series", params={"metric": "revenue"}).status_code == 422
    too_long = seeded.get(f"/campaigns/{campaign}/series",
                          params={"metric": "cost", "from": "2024-01-01", "to": "2026-02-14"})
    assert too_long.status_code == 422


@pytest.mark.parametrize(("value", "currency", "expected"), [
    (12_400, "INR", "₹12,400"),
    (124_000, "INR", "₹1,24,000"),
    (42.5, "INR", "₹42.50"),
    (3_880, "USD", "$3,880"),
])
def test_format_money(value, currency, expected):
    from anometrics.core.formatting import format_money

    assert format_money(value, currency) == expected


def test_other_formatters():
    from anometrics.core.formatting import (
        format_change_pct, format_count, format_date, format_percent,
    )

    assert format_count(2950) == "2,950"
    assert format_percent(0.041) == "4.1%"
    assert format_percent(0.0035) == "0.35%"
    assert format_date(date(2026, 12, 16)) == "16 Dec 2026"
    assert format_change_pct(0.5186) == "+51.9%"
    assert format_change_pct(-0.2738) == "\u221227.4%"   # true minus sign
```

### 5.3 Additional tests you must write

- `test_dashboard_more.py`: pagination envelope limits (`page_size=101` → 422); default KPI range = last 7 complete days (use a fixed clock via dependency override); `is_good` for each KPI direction; campaign table `status` filter.

## 6. Verify script — create exactly

`scripts/verify/pr-11.sh`

```bash
#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-11 verification =="
need jq

step "stack up" make up
for _ in $(seq 1 90); do curl -fsS "$API_BASE/health" >/dev/null 2>&1 && break; sleep 1; done
stack_up
step "migrate" make migrate
step "lint" make lint
step "all tests" make test
step "PR-11 locked tests" bash -c "cd backend && uv run pytest tests/acceptance/test_pr11_dashboard_api.py -q"

if [ "$(psql_q "SELECT count(*) FROM alerts")" = "0" ]; then step "seed demo data" make seed-demo; fi

acc="$(api GET /accounts | jq -r '.items[] | select(.name=="Décor Store") | .id')"
[ -n "$acc" ] && pass "GET /accounts lists Décor Store" || fail "Décor Store missing"
kpis="$(api GET "/accounts/$acc/kpis?from=2026-02-08&to=2026-02-14")"
expect_eq "4+ KPI cards" "$(echo "$kpis" | jq '[.kpis[] | select(.key=="cost" or .key=="clicks" or .key=="conversions" or .key=="cpa")] | length')" "4"
expect_contains "money formatted in rupees" "$(echo "$kpis" | jq -r '.kpis[0].value_display')" "₹"
camp="$(api GET "/accounts/$acc/campaigns?from=2026-02-08&to=2026-02-14" | jq -r '.items[] | select(.name=="Campaign X") | .id')"
spike="$(api GET "/campaigns/$camp/series?metric=cost&from=2026-01-01&to=2026-02-14" | jq -r '.points[] | select(.date=="2026-01-25") | .anomaly.severity')"
expect_eq "spike marker on 2026-01-25" "$spike" "critical"
code="$(curl -s -o /tmp/p.json -w '%{http_code}' "$API_BASE/accounts/00000000-0000-0000-0000-000000000000")"
expect_eq "404 for unknown account" "$code" "404"
expect_eq "problem details code" "$(jq -r .code /tmp/p.json)" "NOT_FOUND"

echo "All PR-11 checks passed."
```

## 7. Manual checks before merge

| # | Check | Expected |
| --- | --- | --- |
| 1 | `bash scripts/verify/pr-11.sh` | All PASS |
| 2 | Open `http://localhost:8000/api/v1/docs` | New endpoints with request/response schemas |
| 3 | Compare a KPI response with the spreadsheet of the CSV for the same week | Same totals |

## 8. PR description (paste)

> **PR-11 — Dashboard API.** Accounts, KPIs with previous period, campaign table, daily series with baseline band (computed by the detection library), problem-details errors, display formatting, temporary all-accounts scope. Linked: AN-040–AN-042; closes AC-20.2, AC-20.3, API parts of AC-20.1 and AC-21.1. Tested: `bash scripts/verify/pr-11.sh` all PASS. Locked test changes: none.

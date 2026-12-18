# PR-12 — Alert endpoints and the committed OpenAPI contract

| Field | Value |
| --- | --- |
| Milestone | M3 API |
| Branch | `api/alerts-endpoints` |
| Backlog | AN-043, AN-045 (AN-044 notifications moves to PR-18, see note) |
| Stories / requirements | US-22, US-23; FR-09, FR-14 |
| Depends on | PR-11 |
| Size | M |

> **Change from `PR_plan.md`:** the `/notifications` endpoints need a logged-in user, so they move to **PR-18** (with the unread count). This PR covers alerts only.

## 1. Goal

Serve the alert list (filters, sorting, paging) and alert detail, and make the API contract a committed file (`openapi/openapi.json`) that CI checks on every PR.

## 2. Context

Read `docs/architecture/api-design.md` §6.5 and database-design §6.3.

## 3. Files

**Add**

| File | Responsibility |
| --- | --- |
| `backend/anometrics/api/schemas/alerts.py` | `AlertListItem`, `AlertDetail`, `AnomalyOut`, `AlertEventOut`, `NotificationOut` (api-design §6.5) |
| `backend/anometrics/api/routers/alerts.py` | `GET /alerts`, `GET /alerts/{alert_id}` |
| `backend/anometrics/services/alerts.py` | List query building and detail assembly (scope-filtered) |
| `backend/scripts/export_openapi.py` | Writes `create_app().openapi()` to `openapi/openapi.json` with `json.dumps(spec, indent=2, sort_keys=True, ensure_ascii=False) + "\n"` |
| `openapi/openapi.json` | Committed contract (generated) |
| `backend/tests/acceptance/test_pr12_alerts_api.py` | **Locked, §5.1** |
| `backend/tests/integration/api/test_alerts_more.py` | Your tests (§5.2) |
| `scripts/verify/pr-12.sh` | **Exact content, §6** |

**Modify**

| File | Change |
| --- | --- |
| `backend/anometrics/main.py` | Register the alerts router |
| `backend/anometrics/repositories/alerts.py` | Filtered list and detail loaders |
| `.github/workflows/ci.yml` | Job `contract`: run `uv run python scripts/export_openapi.py` and fail if `git diff --exit-code openapi/` shows changes; validate with `openapi-spec-validator` |
| `Makefile` | `api-client` → `cd backend && uv run python scripts/export_openapi.py` (frontend part added in PR-13) |
| `backend/pyproject.toml` | Dev dependency `openapi-spec-validator` |
| `docs/architecture/api-design.md` | Link `openapi/openapi.json`; note notifications endpoints move to PR-18 |
| `CHANGELOG.md` | Unreleased: "Alert list and detail API; committed OpenAPI contract" |

## 4. Behaviour

`GET /alerts` query parameters: `account_id` (repeatable), `campaign_id`, `metric` (repeatable; matches any **active** anomaly of the alert), `severity` (repeatable), `status` (repeatable; default = every status except `retracted`), `from`, `to` (on `metric_date`), `muted` (bool), `sort` ∈ `-metric_date` (default; ties by `-created_at`), `severity` (critical → warning → info, ties newest first), `-created_at`; `page`, `page_size`.

List item: `id, account {id, name}, campaign {id, name}, metric_date, severity, status, headline, anomaly_count, is_muted, created_at`.

Detail adds: `what_to_check`, `anomalies` (active and retracted, each with `metric, direction, rule, method, observed, observed_display, baseline, baseline_display, spread, spread_effective, z_score, ratio, threshold, window_start, window_end, baseline_days, severity, status`), `events` (`type, at, user, from_value, to_value, note`), `notifications` (`channel, recipient` masked like `m***@example.com` for emails, `status, sent_at`).

Out-of-scope or unknown alert → 404.

## 5. Tests

### 5.1 Locked acceptance tests — create exactly, never edit

`backend/tests/acceptance/test_pr12_alerts_api.py`

```python
"""PR-12 acceptance tests: alert list (filters, sort, paging), alert detail, OpenAPI contract."""
from __future__ import annotations

import json

import pytest

from tests.helpers.db import REPO_ROOT
from tests.helpers.mini import quick_seed

SEVERITY_ORDER = {"critical": 0, "warning": 1, "info": 2}


@pytest.fixture
def seeded(tmp_path, cli, api):
    quick_seed(cli, tmp_path)
    return api


def _alert_id(sql, campaign, day):
    return str(sql(
        "SELECT a.id FROM alerts a JOIN campaigns c ON c.id = a.campaign_id "
        "WHERE c.external_id = :c AND a.metric_date = :d", c=campaign, d=day,
    )[0]["id"])


@pytest.mark.integration
def test_list_defaults_newest_first_without_retracted(seeded, sql):
    sql("UPDATE alerts SET status = 'retracted' WHERE id = (SELECT id FROM alerts ORDER BY metric_date LIMIT 1)")
    body = seeded.get("/alerts").json()
    items = body["items"]
    assert body["total"] == len(items) and items
    dates = [i["metric_date"] for i in items]
    assert dates == sorted(dates, reverse=True)
    assert all(i["status"] != "retracted" for i in items)
    assert {"id", "account", "campaign", "metric_date", "severity", "status", "headline",
            "anomaly_count", "is_muted", "created_at"} <= set(items[0])


@pytest.mark.integration
def test_pagination(seeded):
    total = seeded.get("/alerts").json()["total"]
    first = seeded.get("/alerts", params={"page": 1, "page_size": 1}).json()
    second = seeded.get("/alerts", params={"page": 2, "page_size": 1}).json()
    assert first["total"] == total and len(first["items"]) == 1
    assert first["items"][0]["id"] != second["items"][0]["id"]
    assert seeded.get("/alerts", params={"page_size": 101}).status_code == 422


@pytest.mark.integration
def test_filter_by_severity_and_status(seeded):
    items = seeded.get("/alerts", params=[("severity", "critical"), ("status", "open")]).json()["items"]
    assert items and all(i["severity"] == "critical" and i["status"] == "open" for i in items)


@pytest.mark.integration
def test_sort_by_severity(seeded):
    items = seeded.get("/alerts", params={"sort": "severity"}).json()["items"]
    ranks = [SEVERITY_ORDER[i["severity"]] for i in items]
    assert ranks == sorted(ranks)


@pytest.mark.integration
def test_filter_by_account(seeded, sql):
    acc2 = str(sql("SELECT id FROM accounts WHERE external_id='ACC2'")[0]["id"])
    items = seeded.get("/alerts", params={"account_id": acc2}).json()["items"]
    assert items and all(i["account"]["id"] == acc2 for i in items)


@pytest.mark.integration
def test_filter_by_metric(seeded, sql):
    items = seeded.get("/alerts", params={"metric": "conversions"}).json()["items"]
    assert _alert_id(sql, "C2", "2026-01-30") in {i["id"] for i in items}


@pytest.mark.integration
def test_alert_detail(seeded, sql):
    alert_id = _alert_id(sql, "C1", "2026-01-25")
    body = seeded.get(f"/alerts/{alert_id}").json()
    assert body["severity"] == "critical" and body["what_to_check"]
    cost = next(a for a in body["anomalies"] if a["metric"] == "cost")
    assert {"metric", "direction", "rule", "method", "observed", "observed_display", "baseline",
            "baseline_display", "spread", "spread_effective", "z_score", "ratio", "threshold",
            "window_start", "window_end", "baseline_days", "severity", "status"} <= set(cost)
    assert cost["observed_display"].startswith("₹") and cost["baseline_days"] == 14
    assert any(e["type"] == "created" for e in body["events"])
    assert body["notifications"] == []


@pytest.mark.integration
def test_unknown_alert_is_404(seeded):
    assert seeded.get("/alerts/00000000-0000-0000-0000-000000000000").status_code == 404


def test_openapi_snapshot_matches_committed_contract():
    from anometrics.core.config import get_settings
    from anometrics.main import create_app

    get_settings.cache_clear()
    generated = create_app().openapi()
    committed = json.loads((REPO_ROOT / "openapi" / "openapi.json").read_text(encoding="utf-8"))
    assert generated == committed, "run `make api-client` and commit openapi/openapi.json"
```

### 5.2 Additional tests you must write

- `test_alerts_more.py`: `from`/`to` filters, `campaign_id` filter, `muted` filter, `-created_at` sort, repeated `severity` values, masked email recipients in detail (insert an email notification row directly).

## 6. Verify script — create exactly

`scripts/verify/pr-12.sh`

```bash
#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-12 verification =="
need jq

step "stack up" make up
for _ in $(seq 1 90); do curl -fsS "$API_BASE/health" >/dev/null 2>&1 && break; sleep 1; done
stack_up
step "migrate" make migrate
step "lint" make lint
step "all tests" make test
step "PR-12 locked tests" bash -c "cd backend && uv run pytest tests/acceptance/test_pr12_alerts_api.py -q"
step "export OpenAPI" make api-client
git diff --quiet -- openapi/ && pass "committed OpenAPI is up to date" || fail "openapi/openapi.json changed: commit it"

if [ "$(psql_q "SELECT count(*) FROM alerts")" = "0" ]; then step "seed demo data" make seed-demo; fi
list="$(api GET "/alerts?severity=critical&status=open&sort=severity")"
n="$(echo "$list" | jq '.items | length')"
[ "$n" -ge 1 ] && pass "critical open alerts listed ($n)" || fail "no critical alerts listed"
expect_eq "only critical returned" "$(echo "$list" | jq '[.items[] | select(.severity != "critical")] | length')" "0"
id="$(echo "$list" | jq -r '.items[0].id')"
detail="$(api GET "/alerts/$id")"
[ "$(echo "$detail" | jq '.anomalies | length')" -ge 1 ] && pass "detail has anomalies" || fail "detail has no anomalies"
expect_eq "detail anomaly has z_score" "$(echo "$detail" | jq '.anomalies[0] | has("z_score")')" "true"

echo "All PR-12 checks passed."
```

## 7. Manual checks before merge

| # | Check | Expected |
| --- | --- | --- |
| 1 | `bash scripts/verify/pr-12.sh` | All PASS |
| 2 | Change a response field name without re-exporting and push | CI `contract` job fails |
| 3 | Add `contract` as a required check | Saved |

## 8. PR description (paste)

> **PR-12 — Alerts API and contract.** Alert list with filters/sort/paging, alert detail with anomalies/events/notifications, committed OpenAPI with CI contract check. Notifications endpoints moved to PR-18. Linked: AN-043, AN-045; closes AC-22.1, AC-22.3 and the API part of AC-23.1. Tested: `bash scripts/verify/pr-12.sh` all PASS. Locked test changes: none.

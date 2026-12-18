# PR-19 — Detection and alert settings with change history

| Field | Value |
| --- | --- |
| Milestone | M5 Product completeness |
| Branch | `settings/detection-and-channels` |
| Backlog | AN-068 |
| Stories / requirements | US-13, US-24; FR-16 |
| Depends on | PR-17 |
| Size | M |

## 1. Goal

Analysts tune detection (method, window, threshold, history, lag, minimum volumes, zero-conversion rule) and choose alert channels per account, with validation and a full change history; detection and notification read the new values on the next run.

## 2. Context

`detection_settings` and `settings_history` tables exist. Read `docs/architecture/api-design.md` §6.7.

## 3. Files

**Add**

| File | Responsibility |
| --- | --- |
| `backend/anometrics/api/schemas/settings.py` | `SettingsIn`/`SettingsOut` exactly as api-design §6.7 (nested `min_volume`, `zero_conversion`, `channels`) with ranges: `window_days` 7–56, `threshold` 2.0–5.0 (message "Threshold must be between 2.0 and 5.0"), `min_history_days` 5–56 and ≤ `window_days` (message "Minimum history cannot be longer than the window"), `lookback_days` 1–14, `conversion_lag_days` 0–7, all minimums ≥ 0, `zero_conversion.min_click_share` 0–1, `channels.email_min_severity` ∈ info/warning/critical, `channels.email_recipients` valid emails (≤ 10) |
| `backend/anometrics/api/routers/settings.py` | `GET`/`PUT /accounts/{account_id}/settings`, `GET /accounts/{account_id}/settings/history` (paginated, newest first: `field, old_value, new_value, changed_by (email), changed_at`) |
| `backend/anometrics/services/settings.py` | Diff old/new; write one `settings_history` row per changed field (field names = DB column names); update `updated_by`, `updated_at` |
| `backend/tests/acceptance/test_pr19_settings.py` | **Locked, §5.1** |
| `frontend/src/app/features/settings/settings-page.ts/.html/.css` | `data-testid="settings-page"`; sections Detection, Minimum volume, Zero-conversion rule, Alert channels, Change history |
| `frontend/src/app/features/settings/settings.routes.ts` | `/settings` (uses the account switcher) |
| Unit spec | `settings-page.spec.ts` |
| `frontend/e2e/tests/settings.spec.ts` | **Locked, §5.2** |
| `scripts/verify/pr-19.sh` | **Exact, §6** |

**Form test IDs:** `setting-method` (select `zscore`/`mad`), `setting-window`, `setting-threshold`, `setting-min-history`, `setting-lookback`, `setting-lag`, `setting-min-impressions-ctr`, `setting-min-clicks-cpc`, `setting-min-clicks-cvr`, `setting-min-conversions`, `setting-min-cost`, `setting-zero-min-baseline`, `setting-zero-click-share`, `setting-in-app` (checkbox), `setting-email` (checkbox), `setting-email-min-severity`, `setting-email-recipients` (textarea, comma-separated), `settings-save`; field errors `field-error-<api field path>` (e.g. `field-error-threshold`); history table `settings-history` with rows `history-row`; nav link `nav-settings`.

**Modify**

| File | Change |
| --- | --- |
| `backend/anometrics/repositories/settings.py` | Update + history writes |
| `backend/anometrics/jobs/notify.py` | Respect `in_app_enabled` (no in-app rows when false) |
| `backend/anometrics/demo.py` | Nothing new needed: the full reset from PR-18 recreates default settings. Confirm it with the verify script |
| `frontend/src/app/app.routes.ts`, `core/layout/app-shell.html` | Route and `nav-settings` |
| `openapi/openapi.json`, `frontend/src/app/core/api/schema.d.ts` | Regenerated |
| `CHANGELOG.md` | Unreleased: "Settings page and API with change history" |

## 4. Implementation notes

`PUT` requires the full object. Server-side validation errors are shown next to the field using the `errors[].field` path from the problem details.

## 5. Tests

### 5.1 Locked backend acceptance tests — create exactly, never edit

`backend/tests/acceptance/test_pr19_settings.py`

```python
"""PR-19 acceptance tests: settings API, validation, history, effect on detection and in-app channel."""
from __future__ import annotations

import pytest

from tests.helpers.mini import prepare_mini

pytestmark = pytest.mark.integration

DEFAULTS = {
    "method": "zscore", "window_days": 14, "threshold": 3.0, "min_history_days": 7,
    "lookback_days": 3, "conversion_lag_days": 2,
    "min_volume": {"impressions_for_ctr": 500, "clicks_for_cpc": 20, "clicks_for_cvr": 30,
                   "conversions": 2, "cost": 1.0},
    "zero_conversion": {"min_baseline": 3, "min_click_share": 0.5},
    "channels": {"in_app": True, "email": True, "email_min_severity": "warning", "email_recipients": []},
}


@pytest.fixture
def account(tmp_path, cli, api, sql):
    manifest = prepare_mini(tmp_path)
    cli("pipeline", "--source", "dataset", "--manifest", manifest, "--as-of", "2026-01-02")
    api.get("/accounts")
    acc = str(sql("SELECT id FROM accounts WHERE external_id='ACC1'")[0]["id"])
    return {"id": acc, "manifest": manifest}


def _put(api, account_id, **changes):
    body = {**DEFAULTS, **changes}
    return api.put(f"/accounts/{account_id}/settings", json=body)


def _fields(response):
    return {e["field"]: e["message"] for e in response.json()["errors"]}


def test_get_returns_defaults(account, api):
    body = api.get(f"/accounts/{account['id']}/settings").json()
    for key, value in DEFAULTS.items():
        assert body[key] == value, key
    assert "updated_at" in body


def test_put_round_trip(account, api):
    response = _put(api, account["id"], method="mad", window_days=28, threshold=3.5,
                    channels={**DEFAULTS["channels"], "email_recipients": ["meera@example.com"]})
    assert response.status_code == 200
    body = api.get(f"/accounts/{account['id']}/settings").json()
    assert (body["method"], body["window_days"], body["threshold"]) == ("mad", 28, 3.5)
    assert body["channels"]["email_recipients"] == ["meera@example.com"]


def test_threshold_out_of_range(account, api):
    response = _put(api, account["id"], threshold=9)
    assert response.status_code == 422
    assert _fields(response)["threshold"] == "Threshold must be between 2.0 and 5.0"


def test_min_history_longer_than_window(account, api):
    response = _put(api, account["id"], min_history_days=20)
    assert response.status_code == 422 and "min_history_days" in _fields(response)


def test_invalid_recipient_email(account, api):
    response = _put(api, account["id"], channels={**DEFAULTS["channels"], "email_recipients": ["not-an-email"]})
    assert response.status_code == 422
    assert any("email_recipients" in field for field in _fields(response))


def test_history_records_each_changed_field(account, api):
    _put(api, account["id"], method="mad", threshold=3.5)
    items = api.get(f"/accounts/{account['id']}/settings/history").json()["items"]
    changed = {i["field"]: i for i in items}
    assert set(changed) == {"method", "threshold"}
    assert changed["method"]["old_value"] == "zscore" and changed["method"]["new_value"] == "mad"
    assert changed["threshold"]["changed_by"] == "tester@example.com"
    assert changed["threshold"]["changed_at"]


def test_new_settings_apply_to_the_next_detection(account, api, cli, sql):
    assert _put(api, account["id"], method="mad", window_days=28, threshold=3.5).status_code == 200
    cli("demo", "seed", "--manifest", account["manifest"], "--until", "2026-01-26")
    rows = sql("SELECT an.method, an.rule, an.threshold, an.baseline_days FROM anomalies an "
               "JOIN campaigns c ON c.id = an.campaign_id "
               "WHERE c.external_id='C1' AND an.metric='cost' AND an.metric_date='2026-01-25'")
    assert rows, "spike still detected with MAD"
    assert rows[0]["method"] == "mad" and rows[0]["rule"] == "mad"
    assert float(rows[0]["threshold"]) == 3.5
    assert 14 < rows[0]["baseline_days"] <= 28


def test_in_app_channel_off_means_no_in_app_notifications(account, api, cli, sql):
    channels = {**DEFAULTS["channels"], "in_app": False}
    assert _put(api, account["id"], channels=channels).status_code == 200
    cli("demo", "seed", "--manifest", account["manifest"], "--until", "2026-01-26")
    count = sql("SELECT count(*) AS n FROM notifications n JOIN alerts a ON a.id = n.alert_id "
                "JOIN accounts acc ON acc.id = a.account_id "
                "WHERE acc.external_id='ACC1' AND n.channel='in_app'")[0]["n"]
    assert count == 0
```

### 5.2 Locked E2E test — create exactly, never edit

`frontend/e2e/tests/settings.spec.ts`

```ts
import { expect, test } from '../support/fixtures';

test('E2E-06: settings are validated, saved, kept and audited', async ({ page, checkA11y }) => {
  await page.goto('/settings');
  await page.getByTestId('account-switcher').selectOption({ label: 'Décor Store' });
  await expect(page.getByTestId('settings-page')).toBeVisible();
  await checkA11y();

  await page.getByTestId('setting-threshold').fill('9');
  await page.getByTestId('settings-save').click();
  await expect(page.getByTestId('field-error-threshold')).toContainText('Threshold must be between 2.0 and 5.0');

  await page.getByTestId('setting-method').selectOption('mad');
  await page.getByTestId('setting-window').fill('28');
  await page.getByTestId('setting-threshold').fill('3.5');
  await page.getByTestId('settings-save').click();
  await expect(page.getByTestId('toast')).toContainText('Settings saved');

  await page.reload();
  await expect(page.getByTestId('setting-method')).toHaveValue('mad');
  await expect(page.getByTestId('setting-window')).toHaveValue('28');
  await expect(page.getByTestId('setting-threshold')).toHaveValue('3.5');
  await expect(page.getByTestId('settings-history')).toContainText('threshold');
  await expect(page.getByTestId('settings-history').getByTestId('history-row').first()).toContainText('sana@example.com');
});
```

### 5.3 Additional tests you must write

- Backend: out-of-scope account → 404 on all three endpoints; `PUT` with an unknown extra field → 422; history pagination.
- Frontend unit: client-side validation mirrors the server ranges; server field errors are mapped to `field-error-*`.

## 6. Verify script — create exactly

`scripts/verify/pr-19.sh`

```bash
#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-19 verification =="

step "stack up" make up
for _ in $(seq 1 120); do curl -fsS "$WEB_BASE" >/dev/null 2>&1 && curl -fsS "$API_BASE/health" >/dev/null 2>&1 && break; sleep 1; done
stack_up
step "migrate" make migrate
step "lint" make lint
step "all unit + integration tests" make test
step "PR-19 locked backend tests" bash -c "cd backend && uv run pytest tests/acceptance/test_pr19_settings.py -q"
step "API client regenerated" make api-client
git diff --quiet -- openapi/ frontend/src/app/core/api/ && pass "contract committed" || fail "commit regenerated contract"
step "E2E: whole suite" make e2e
step "E2E: whole suite again (settings reset by the fixture)" bash -c "cd frontend && npm run e2e"
expect_eq "demo account settings back to defaults after re-seed" \
  "$(make -s seed-e2e >/dev/null 2>&1; psql_q "SELECT method || ':' || window_days FROM detection_settings ds JOIN accounts a ON a.id=ds.account_id WHERE a.external_id='ACC1'")" "zscore:14"

echo "All PR-19 checks passed."
```

## 7. Manual checks before merge

| # | Check | Expected |
| --- | --- | --- |
| 1 | `bash scripts/verify/pr-19.sh` | All PASS |
| 2 | Change settings in the UI, run `anometrics detect` in the container | New anomalies use the new method/window |

## 8. PR description (paste)

> **PR-19 — Settings.** Settings API with server-side validation and per-field history; settings page with field errors; in-app channel switch respected; E2E fixture (full reset) restores default settings. Linked: AN-068; closes AC-13.1–AC-13.3, AC-24.2 (AC-24.1 completed with email in PR-20). Tested: `bash scripts/verify/pr-19.sh` all PASS. Locked test changes: none.

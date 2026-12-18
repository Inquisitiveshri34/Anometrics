# PR-18 — Alert status workflow, campaign mutes, notifications and unread badge

| Field | Value |
| --- | --- |
| Milestone | M5 Product completeness |
| Branch | `alerts/workflow` |
| Backlog | AN-065, AN-066, AN-067, AN-044 (moved here) |
| Stories / requirements | US-17, US-18, US-19; FR-10 (in-app UI), FR-11, FR-21, FR-24 |
| Depends on | PR-17 |
| Size | M |

## 1. Goal

Users act on alerts (acknowledge, dismiss, mark false positive, with notes and history, one by one or in bulk), mute campaigns during planned changes, and see their in-app notifications with an unread count.

## 2. Context

Alerts, events and notifications tables exist; detection already sets `is_muted` when a mute is active and skips notifying (PR-10). Auth and scope exist (PR-17).

## 3. Files

**Add (backend)**

| File | Responsibility |
| --- | --- |
| `backend/anometrics/alerts/workflow.py` | Pure: `ALLOWED = {"open": {"acknowledged", "dismissed", "false_positive"}, "acknowledged": {"dismissed", "false_positive"}}`; `can_transition(from_status, to_status) -> bool`; `retracted` is system-only (never via API) |
| `backend/anometrics/repositories/mutes.py` | Create, end, `active_mute(campaign_id, at)` |
| `backend/anometrics/api/schemas/mutes.py`, `api/schemas/notifications.py` | Request/response models |
| `backend/anometrics/api/routers/notifications.py` | `GET /notifications?unread=&page=` (current user's in-app notifications with alert headline, severity, alert ID), `GET /notifications/unread-count` → `{"count": n}`, `POST /notifications/{id}/read` → 204 |
| `backend/tests/acceptance/test_pr18_workflow.py` | **Locked, §5.1** |

**Add (frontend)**

| File | Responsibility |
| --- | --- |
| `frontend/src/app/features/alerts/alert-status-actions.ts/.html` | Buttons `status-acknowledge`, `status-dismiss`, `status-false-positive` (only allowed ones shown); dialog with `<textarea data-testid="status-note">` and `status-confirm` |
| `frontend/src/app/features/alerts/mute-dialog.ts/.html` | `mute-button` opens a dialog: `<select data-testid="mute-days">` (1, 3, 7, 14), `mute-reason`, `mute-confirm`; after muting, `data-testid="muted-label"` "Muted until <date>" with an "End mute" button `mute-end` |
| `frontend/src/app/core/layout/unread-badge.ts/.html` | `data-testid="unread-badge"` with the number (hidden when 0) and `aria-label="<n> unread alerts"`; polls every 60 s and after any notification is read |
| `frontend/src/app/core/layout/notifications-panel.ts/.html/.css` | `notifications-button` toggles `notifications-panel`; items `notification-item` (severity, campaign, headline, relative time); clicking marks read and opens the alert |
| Bulk actions on the list | Row checkboxes `alert-select`; `bulk-acknowledge` button |
| Unit specs | `alert-status-actions.spec.ts`, `mute-dialog.spec.ts`, `unread-badge.spec.ts`, `notifications-panel.spec.ts` |
| `frontend/e2e/tests/alert-workflow.spec.ts` | **Locked, §5.2** |
| `scripts/verify/pr-18.sh` | **Exact, §6** |

**Modify**

| File | Change |
| --- | --- |
| `backend/anometrics/api/routers/alerts.py` | `PATCH /alerts/{id}` (`{status, note?}`) → 200 alert detail; 409 `INVALID_STATUS_TRANSITION`; `POST /alerts/bulk-status` (`{alert_ids (≤100), status, note?}`) → `{updated: [ids], failed: [{id, code}]}` |
| `backend/anometrics/api/routers/campaigns.py` | `POST /campaigns/{id}/mutes` (`{days ∈ {1,3,7,14}, reason?}`) → 201 `{id, campaign_id, starts_at, ends_at, reason}`; `DELETE /campaigns/{id}/mutes/{mute_id}` → 204 (sets `ends_at = now()`) |
| `backend/anometrics/services/alerts.py` | Status changes write `status`, `status_note`, `status_changed_by`, `status_changed_at` and an `alert_events` row (`event_type='status_changed'`, `from_value`, `to_value`, `user_id`, `note`) |
| `backend/anometrics/services/dashboard.py` | Campaign table `muted_until` from the active mute |
| `backend/anometrics/jobs/notify.py`, `jobs/detect.py` | When the campaign is muted at notification time: alert `is_muted = true`, event `muted`, and notifications are written with `status='skipped_muted'` (no delivery) |
| `backend/anometrics/demo.py` | `--fixture e2e` becomes a **full reset**: delete every row belonging to the dataset's accounts (notifications, alert events, anomalies, alerts, mutes, metrics, campaigns, settings, settings history, job runs, the accounts themselves), create the demo users and their links **before** replaying (so they receive notifications), then replay from scratch. This makes every E2E run start from the same state (statuses, mutes, unread counts) |
| `frontend/src/app/features/alerts/alert-detail-page.html`, `alert-list-page.html`, `core/layout/app-shell.html` | Wire actions, mute, badge, panel |
| `openapi/openapi.json`, `frontend/src/app/core/api/schema.d.ts` | Regenerated |
| `CHANGELOG.md` | Unreleased: "Alert workflow, mutes, notifications and unread badge" |

## 4. Implementation notes

The PATCH is idempotent for the same target status (acknowledged → acknowledged returns 200 without a new event).

## 5. Tests

### 5.1 Locked backend acceptance tests — create exactly, never edit

`backend/tests/acceptance/test_pr18_workflow.py`

```python
"""PR-18 acceptance tests: status workflow, bulk updates, mutes, notifications."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from tests.helpers.mini import prepare_mini, quick_seed

pytestmark = pytest.mark.integration


def _alert(sql, campaign="C1", day="2026-01-25"):
    return str(sql("SELECT a.id FROM alerts a JOIN campaigns c ON c.id = a.campaign_id "
                   "WHERE c.external_id = :c AND a.metric_date = :d", c=campaign, d=day)[0]["id"])


@pytest.mark.parametrize(("source", "target", "allowed"), [
    ("open", "acknowledged", True), ("open", "dismissed", True), ("open", "false_positive", True),
    ("acknowledged", "dismissed", True), ("acknowledged", "false_positive", True),
    ("acknowledged", "open", False), ("dismissed", "open", False), ("false_positive", "open", False),
    ("open", "retracted", False), ("dismissed", "acknowledged", False),
])
def test_transition_table(source, target, allowed):
    from anometrics.alerts.workflow import can_transition

    assert can_transition(source, target) is allowed


def test_acknowledge_with_note_records_who_and_when(tmp_path, cli, api, sql):
    quick_seed(cli, tmp_path)
    alert_id = _alert(sql)
    response = api.patch(f"/alerts/{alert_id}", json={"status": "acknowledged", "note": "Budget typo fixed"})
    assert response.status_code == 200 and response.json()["status"] == "acknowledged"
    row = sql("SELECT a.status, a.status_note, a.status_changed_at, u.email FROM alerts a "
              "JOIN users u ON u.id = a.status_changed_by WHERE a.id = :a", a=alert_id)[0]
    assert row["status_note"] == "Budget typo fixed" and row["email"] == "tester@example.com"
    assert row["status_changed_at"] is not None
    event = sql("SELECT from_value, to_value, note FROM alert_events WHERE alert_id = :a "
                "AND event_type = 'status_changed'", a=alert_id)
    assert event == [{"from_value": "open", "to_value": "acknowledged", "note": "Budget typo fixed"}]


def test_invalid_transition_is_conflict(tmp_path, cli, api, sql):
    quick_seed(cli, tmp_path)
    alert_id = _alert(sql)
    assert api.patch(f"/alerts/{alert_id}", json={"status": "dismissed"}).status_code == 200
    response = api.patch(f"/alerts/{alert_id}", json={"status": "open"})
    assert response.status_code == 409 and response.json()["code"] == "INVALID_STATUS_TRANSITION"


def test_bulk_status_reports_partial_results(tmp_path, cli, api, sql):
    quick_seed(cli, tmp_path)
    good = _alert(sql)
    missing = "00000000-0000-0000-0000-000000000000"
    body = api.post("/alerts/bulk-status", json={"alert_ids": [good, missing], "status": "acknowledged"}).json()
    assert body["updated"] == [good]
    assert body["failed"] == [{"id": missing, "code": "NOT_FOUND"}]


def test_mute_create_validate_and_end(tmp_path, cli, api, sql):
    quick_seed(cli, tmp_path)
    campaign = str(sql("SELECT id FROM campaigns WHERE external_id='C1'")[0]["id"])
    assert api.post(f"/campaigns/{campaign}/mutes", json={"days": 5}).status_code == 422
    created = api.post(f"/campaigns/{campaign}/mutes", json={"days": 3, "reason": "Sale launch"})
    assert created.status_code == 201
    ends_at = datetime.fromisoformat(created.json()["ends_at"].replace("Z", "+00:00"))
    expected = datetime.now(timezone.utc) + timedelta(days=3)
    assert abs((ends_at - expected).total_seconds()) < 120
    assert api.delete(f"/campaigns/{campaign}/mutes/{created.json()['id']}").status_code == 204
    assert sql("SELECT count(*) AS n FROM campaign_mutes WHERE ends_at > now()")[0]["n"] == 0


def test_muted_campaign_alert_is_stored_but_not_delivered(tmp_path, cli, api, sql):
    manifest = prepare_mini(tmp_path)
    cli("demo", "seed", "--manifest", manifest, "--until", "2026-01-24")
    api.get("/accounts")                       # creates the tester user linked to every account
    campaign = str(sql("SELECT id FROM campaigns WHERE external_id='C1'")[0]["id"])
    assert api.post(f"/campaigns/{campaign}/mutes", json={"days": 3}).status_code == 201
    cli("pipeline", "--source", "dataset", "--manifest", manifest, "--as-of", "2026-01-26")
    alert = sql("SELECT a.id, a.is_muted FROM alerts a JOIN campaigns c ON c.id = a.campaign_id "
                "WHERE c.external_id='C1' AND a.metric_date='2026-01-25'")[0]
    assert alert["is_muted"] is True
    statuses = {r["status"] for r in sql("SELECT status FROM notifications WHERE alert_id = :a", a=alert["id"])}
    assert statuses == {"skipped_muted"}


def test_expired_mute_does_not_block_notifications(tmp_path, cli, api, sql):
    manifest = prepare_mini(tmp_path)
    cli("demo", "seed", "--manifest", manifest, "--until", "2026-01-29")
    api.get("/accounts")
    campaign = str(sql("SELECT id FROM campaigns WHERE external_id='C2'")[0]["id"])
    api.post(f"/campaigns/{campaign}/mutes", json={"days": 1})
    sql("UPDATE campaign_mutes SET ends_at = now() - interval '1 minute'")
    cli("pipeline", "--source", "dataset", "--manifest", manifest, "--as-of", "2026-01-31")
    alert = sql("SELECT a.id, a.is_muted FROM alerts a JOIN campaigns c ON c.id = a.campaign_id "
                "WHERE c.external_id='C2' AND a.metric_date='2026-01-30'")[0]
    assert alert["is_muted"] is False
    statuses = {r["status"] for r in sql("SELECT status FROM notifications WHERE alert_id = :a", a=alert["id"])}
    assert "sent" in statuses


def test_notifications_list_unread_count_and_read(tmp_path, cli, api, sql):
    manifest = prepare_mini(tmp_path)
    cli("pipeline", "--source", "dataset", "--manifest", manifest, "--as-of", "2026-01-02")
    api.get("/accounts")
    cli("demo", "seed", "--manifest", manifest, "--until", "2026-02-15")
    count = api.get("/notifications/unread-count").json()["count"]
    assert count >= 4
    items = api.get("/notifications", params={"unread": "true"}).json()["items"]
    assert len(items) == min(count, 25)
    assert {"id", "alert_id", "severity", "headline", "created_at", "read_at"} <= set(items[0])
    assert api.post(f"/notifications/{items[0]['id']}/read").status_code == 204
    assert api.get("/notifications/unread-count").json()["count"] == count - 1
```

### 5.2 Locked E2E test — create exactly, never edit

`frontend/e2e/tests/alert-workflow.spec.ts`

```ts
import { expect, test } from '../support/fixtures';

test('E2E-04: acknowledging with a note updates status and history', async ({ page, checkA11y }) => {
  await page.goto('/alerts?severity=critical&status=open');
  await page.getByTestId('alert-row').first().getByTestId('alert-link').click();
  await page.getByTestId('status-acknowledge').click();
  await page.getByTestId('status-note').fill('Budget fixed in Google Ads');
  await page.getByTestId('status-confirm').click();
  await expect(page.getByTestId('alert-status')).toContainText('Acknowledged');
  await expect(page.getByTestId('alert-events')).toContainText('Budget fixed in Google Ads');
  await expect(page.getByTestId('status-acknowledge')).toHaveCount(0);
  await checkA11y();
});

test('E2E-05: a campaign can be muted for three days', async ({ page }) => {
  await page.goto('/alerts?severity=critical');
  await page.getByTestId('alert-row').first().getByTestId('alert-link').click();
  await page.getByTestId('mute-button').click();
  await page.getByTestId('mute-days').selectOption('3');
  await page.getByTestId('mute-reason').fill('Sale launch');
  await page.getByTestId('mute-confirm').click();
  await expect(page.getByTestId('muted-label')).toContainText('Muted until');
});

test.describe('as meera', () => {
  test.use({ loginAs: 'meera' });

  test('E2E-08: opening a notification lowers the unread count', async ({ page }) => {
    await page.goto('/overview');
    const badge = page.getByTestId('unread-badge');
    await expect(badge).toBeVisible();
    const before = Number(await badge.innerText());
    expect(before).toBeGreaterThan(0);
    await page.getByTestId('notifications-button').click();
    await page.getByTestId('notifications-panel').getByTestId('notification-item').first().click();
    await expect(page).toHaveURL(/\/alerts\/[0-9a-f-]{36}/);
    await expect(badge).toHaveText(String(before - 1));
  });
});
```

### 5.3 Additional tests you must write

- Backend: PATCH idempotency; `retracted` cannot be set by users (422/409); bulk with > 100 IDs → 422; notifications of other users are not visible.
- Frontend unit: actions show only allowed transitions; badge hides at 0 and has the aria-label; panel marks read.

## 6. Verify script — create exactly

`scripts/verify/pr-18.sh`

```bash
#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-18 verification =="

step "stack up" make up
for _ in $(seq 1 120); do curl -fsS "$WEB_BASE" >/dev/null 2>&1 && curl -fsS "$API_BASE/health" >/dev/null 2>&1 && break; sleep 1; done
stack_up
step "migrate" make migrate
step "lint" make lint
step "all unit + integration tests" make test
step "PR-18 locked backend tests" bash -c "cd backend && uv run pytest tests/acceptance/test_pr18_workflow.py -q"
step "API client regenerated" make api-client
git diff --quiet -- openapi/ frontend/src/app/core/api/ && pass "contract committed" || fail "commit regenerated contract"
step "E2E: whole suite (seed rebuilds demo data)" make e2e
step "E2E: whole suite again (repeatable)" bash -c "cd frontend && npm run e2e"

echo "All PR-18 checks passed."
```

## 7. Manual checks before merge

| # | Check | Expected |
| --- | --- | --- |
| 1 | `bash scripts/verify/pr-18.sh` | All PASS |
| 2 | Acknowledge an alert, then try to reopen it via `curl -X PATCH …` | 409 |
| 3 | Mute a campaign and replay a day with a planted anomaly for it | "Muted until" label; no new notification |

## 8. PR description (paste)

> **PR-18 — Alert workflow.** Status transitions with notes and history, bulk updates, campaign mutes (stored-but-silent alerts), notifications list/read/unread count, notifications panel and badge; the E2E fixture now rebuilds demo data from scratch. Linked: AN-044, AN-065–AN-067; closes AC-17.1, AC-17.2, AC-18.1, AC-18.2, AC-19.1. Tested: `bash scripts/verify/pr-18.sh` all PASS. Locked test changes: none.

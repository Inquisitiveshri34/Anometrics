# PR-16 — Alert list and alert detail · MVP v0.1.0

| Field | Value |
| --- | --- |
| Milestone | M4 MVP dashboard (exit) |
| Branch | `web/alerts` |
| Backlog | AN-054, AN-055 |
| Stories / requirements | US-22, US-23; FR-14; FR-09 (display) |
| Depends on | PR-14, PR-15 |
| Size | L |

> **Change from `PR_plan.md`:** the notifications panel moves to PR-18 (it needs a logged-in user).

## 1. Goal

Complete the MVP: triage alerts in a filterable, sortable list across accounts, open one to see exactly why it was raised, and reach it from the chart marker. Tag **v0.1.0**.

## 2. Context

API: `GET /alerts` (filters/sort/paging) and `GET /alerts/{id}`. The trend chart emits `anomalySelected(alertId)`.

## 3. Files

**Add**

| File | Responsibility |
| --- | --- |
| `frontend/src/app/features/alerts/alerts.routes.ts` | `/alerts` (with `allowAll`), `/alerts/:id` |
| `frontend/src/app/features/alerts/alert-list-page.ts/.html/.css` | `data-testid="alerts-page"`; filters, sort, table, pagination; all state in the URL |
| `frontend/src/app/features/alerts/alert-filters.ts/.html` | Labelled controls: `filter-account` (first option "All accounts", value `""`), `filter-severity` (`""`, `critical`, `warning`, `info`), `filter-status` (`""` = not retracted, `open`, `acknowledged`, `dismissed`, `false_positive`), `filter-metric` (`""` + 8 metrics), `filter-from`, `filter-to` (date inputs), `sort-select` (`-metric_date` "Newest first", `severity` "Most severe first") |
| `frontend/src/app/features/alerts/alert-detail-page.ts/.html/.css` | `alert-headline`, `alert-severity` (severity badge), `alert-status`, `alert-what-to-check`, anomalies table `alert-anomalies` with rows `alert-anomaly-row` (`data-metric`) showing metric, direction, observed, usual, change (×/%), z-score, window dates, baseline days, method, severity; `alert-chart` (reuses `TrendChart` for the headline metric, 60 days ending at the alert date + 7 days); `alert-events` timeline |
| Unit specs | `alert-list-page.spec.ts`, `alert-filters.spec.ts`, `alert-detail-page.spec.ts` (§5.2) |
| `frontend/e2e/tests/alerts.spec.ts` | **Locked, §5.1** |
| `scripts/verify/pr-16.sh` | **Exact, §6** |

**List details**

- Rows `data-testid="alert-row"` with attributes `data-severity` and `data-status`; columns: Severity badge, Date, Account, Campaign, Headline (link `data-testid="alert-link"` → `/alerts/{id}`), Status.
- URL keys: `account`, `severity`, `status`, `metric`, `from`, `to`, `sort`, `page`. Reloading or sharing the URL restores the view.
- Pagination: `page-prev`, `page-next` buttons, `page-info` text "Page X of Y"; page size 25.

**Modify**

| File | Change |
| --- | --- |
| `frontend/src/app/app.routes.ts` | Real alerts routes (replace the placeholder) |
| `frontend/src/app/features/campaign/campaign-page.ts` | Marker selection navigates to the detail page (if not already) |
| `CHANGELOG.md` | Release section `## [0.1.0] — MVP` listing M0–M4 features |
| `README.md` | "Try it locally" (`make up`, `make migrate`, `make seed-demo`, open `http://localhost:4200`) and an MVP screenshot (synthetic data) |

## 4. Implementation notes

- Keep the filter form keyboard-friendly; apply filters on change (no separate "Apply" button needed) and debounce date inputs.
- Detail page should work when opened directly by URL (deep link).

## 5. Tests

### 5.1 Locked E2E test — create exactly, never edit

`frontend/e2e/tests/alerts.spec.ts`

```ts
import type { Page } from '@playwright/test';
import { expect, test } from '../support/fixtures';

async function openCampaignX(page: Page) {
  await page.goto('/overview');
  await page.getByTestId('account-switcher').selectOption({ label: 'Décor Store' });
  await page.getByTestId('campaign-row').filter({ hasText: 'Campaign X' }).getByTestId('campaign-link').click();
  await expect(page.getByTestId('trend-chart')).toBeVisible();
}

test('E2E-02: the spike marker opens an alert detail that explains it', async ({ page, checkA11y }) => {
  await openCampaignX(page);
  await page.getByTestId('anomaly-marker').filter({ hasText: '25 Jan 2026' }).click();
  await expect(page).toHaveURL(/\/alerts\/[0-9a-f-]{36}/);
  await expect(page.getByTestId('alert-headline')).toContainText('Campaign X');
  await expect(page.getByTestId('alert-severity')).toContainText('Critical');
  const cost = page.locator('[data-testid="alert-anomaly-row"][data-metric="cost"]');
  await expect(cost).toBeVisible();
  await expect(cost).toContainText('₹');
  await expect(page.getByTestId('alert-what-to-check')).not.toBeEmpty();
  await expect(page.getByTestId('alert-chart')).toBeVisible();
  await expect(page.getByTestId('alert-events')).toContainText(/created/i);
  await checkA11y();
});

test('E2E-03: filters and sort are applied and kept in the URL', async ({ page }) => {
  await page.goto('/alerts');
  await expect(page.getByTestId('alerts-page')).toBeVisible();
  await page.getByTestId('filter-severity').selectOption('critical');
  await page.getByTestId('filter-status').selectOption('open');
  await page.getByTestId('sort-select').selectOption('severity');
  await expect(page).toHaveURL(/severity=critical/);
  await expect(page).toHaveURL(/status=open/);
  await expect(page).toHaveURL(/sort=severity/);
  const rows = page.getByTestId('alert-row');
  await expect(rows.first()).toBeVisible();
  for (const severity of await rows.evaluateAll((els) => els.map((e) => e.getAttribute('data-severity')))) {
    expect(severity).toBe('critical');
  }
  await page.reload();
  await expect(page.getByTestId('filter-severity')).toHaveValue('critical');
  await expect(page.getByTestId('filter-status')).toHaveValue('open');
});

test('alerts from all accounts are shown by default', async ({ page }) => {
  await page.goto('/alerts');
  await expect(page.getByTestId('filter-account')).toHaveValue('');
  await expect(page.getByTestId('alerts-page')).toContainText('Décor Store');
  await expect(page.getByTestId('alerts-page')).toContainText('Client B Fitness');
});

test('a filtered list can be opened directly from a shared link', async ({ page }) => {
  await page.goto('/alerts?severity=critical&sort=severity');
  await expect(page.getByTestId('filter-severity')).toHaveValue('critical');
  await expect(page.getByTestId('sort-select')).toHaveValue('severity');
});

test('an alert opens from the list', async ({ page }) => {
  await page.goto('/alerts?severity=critical');
  await page.getByTestId('alert-row').first().getByTestId('alert-link').click();
  await expect(page).toHaveURL(/\/alerts\/[0-9a-f-]{36}/);
  await expect(page.getByTestId('alert-headline')).not.toBeEmpty();
});
```

### 5.2 Additional tests you must write (unit)

- `alert-filters.spec.ts`: each control writes its URL key; clearing removes it.
- `alert-list-page.spec.ts`: query parameters sent to the API; pagination buttons and `page-info`.
- `alert-detail-page.spec.ts`: renders every anomaly field; deep link loads the alert.

## 6. Verify script — create exactly

`scripts/verify/pr-16.sh`

```bash
#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-16 verification (MVP) =="

step "stack up" make up
for _ in $(seq 1 120); do curl -fsS "$WEB_BASE" >/dev/null 2>&1 && curl -fsS "$API_BASE/health" >/dev/null 2>&1 && break; sleep 1; done
stack_up
step "migrate" make migrate
step "lint" make lint
step "all unit + integration tests" make test
step "E2E: full suite so far" make e2e
step "frontend build within budget" bash -c "cd frontend && npm run build"
grep -q "\[0.1.0\]" CHANGELOG.md && pass "CHANGELOG has the 0.1.0 section" || fail "add the 0.1.0 section to CHANGELOG.md"

echo "All PR-16 checks passed. After merging: git tag v0.1.0 && git push --tags"
```

## 7. Manual checks before merge

| # | Check | Expected |
| --- | --- | --- |
| 1 | `bash scripts/verify/pr-16.sh` | All PASS |
| 2 | **Fresh-clone test**: clone into a new folder, `make up && make migrate && make seed-demo`, open the app | The planted spike shows as an alert on the overview, the chart and the detail |
| 3 | Copy a filtered alerts URL into a private window | Same filtered view |
| 4 | After merge: `git tag v0.1.0 && git push --tags`; create a GitHub Release with a short screen recording | Release published |

## 8. PR description (paste)

> **PR-16 — Alerts UI · MVP.** Alert list with URL-backed filters, sort and paging across accounts; alert detail with anomalies, chart and events; chart markers link to details. Linked: AN-054, AN-055; closes AC-21.2, AC-22.1, AC-22.2, AC-22.3, AC-23.1. Tested: `bash scripts/verify/pr-16.sh` all PASS; fresh-clone MVP check done. Locked test changes: none.

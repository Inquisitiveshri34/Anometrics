# PR-14 — Overview page: KPI cards, campaign table, latest alerts

| Field | Value |
| --- | --- |
| Milestone | M4 MVP dashboard |
| Branch | `web/overview` |
| Backlog | AN-052 |
| Stories / requirements | US-20; FR-12; NFR-10 |
| Depends on | PR-13 |
| Size | M |

## 1. Goal

The first screen answers "how is this account doing?" in seconds: four KPI cards with change versus the previous period, a sortable campaign table and the latest open alerts.

## 2. Context

Shell, typed API client, account context and Playwright exist. API endpoints: `/accounts`, `/accounts/{id}/kpis`, `/accounts/{id}/campaigns`, `/alerts`.

## 3. Files

**Add**

| File | Responsibility |
| --- | --- |
| `frontend/src/app/features/overview/overview-page.ts/.html/.css` | Range selector, KPI row, campaign table, latest alerts (replaces the placeholder) |
| `frontend/src/app/features/overview/overview.routes.ts` | Lazy route |
| `frontend/src/app/features/overview/campaign-table.ts/.html/.css` | Sortable table |
| `frontend/src/app/features/overview/latest-alerts.ts/.html` | Five most recent open alerts for the account |
| `frontend/src/app/shared/components/kpi-card/kpi-card.ts/.html/.css` | One KPI |
| `frontend/src/app/shared/components/severity-badge/severity-badge.ts/.html/.css` | Text + icon: `▲ Critical`, `● Warning`, `◆ Info` |
| `frontend/src/app/shared/date-range.ts` | `rangeEndingAt(lastDataDate, days) -> {from, to}` |
| Unit specs | `kpi-card.spec.ts`, `campaign-table.spec.ts`, `overview-page.spec.ts`, `date-range.spec.ts` (§5.2) |
| `frontend/e2e/tests/overview.spec.ts` | **Locked, §5.1** |
| `scripts/verify/pr-14.sh` | **Exact, §6** |

**Behaviour**

- **Date range:** the range always **ends at the selected account's `last_data_date`** (latest day with data), not at today's date. Options 7 / 14 / 30 days (`data-testid="range-select"`, URL parameter `range`, default 7). The page passes explicit `from`/`to` to the API.
- **KPI cards** (`data-testid="kpi-card-cost"`, `kpi-card-clicks`, `kpi-card-conversions`, `kpi-card-cpa`) each contain `data-testid="kpi-value"` (`value_display`) and `data-testid="kpi-change"` with text like `Up 51.9% vs previous 7 days (worse)` / `Down 4.0% vs previous 7 days (better)` / `No previous data`. Colour follows `is_good`, but the words "better"/"worse" always appear.
- **Campaign table** `data-testid="campaign-table"`: rows `data-testid="campaign-row"` with a link `data-testid="campaign-link"` to `/campaigns/{id}`; columns Campaign, Status, Spend, Clicks, Conversions, Cost per conversion, Open alerts. Sortable headers are `<button>`s inside `<th>` with `data-testid="campaign-sort-<key>"` (`name`, `cost`, `clicks`, `conversions`, `cpa`, `open_alerts`); the `<th>` carries `aria-sort`.
- **Latest alerts** `data-testid="latest-alerts"`: items `data-testid="latest-alert"` with a severity badge and the headline, linking to `/alerts/{id}`; empty state "No open alerts" when none.

**Modify**

| File | Change |
| --- | --- |
| `frontend/src/app/app.routes.ts` | `overview` → real page |
| `frontend/src/styles.css` | Card/table tokens |
| `CHANGELOG.md` | Unreleased: "Overview page" |

## 4. Implementation notes

Use `computed` signals for derived values; one request per data block; show skeleton states while loading.

## 5. Tests

### 5.1 Locked E2E test — create exactly, never edit

`frontend/e2e/tests/overview.spec.ts`

```ts
import { expect, test } from '../support/fixtures';

const KPIS = ['cost', 'clicks', 'conversions', 'cpa'];

async function openDecorStore(page: import('@playwright/test').Page) {
  await page.goto('/overview');
  await page.getByTestId('account-switcher').selectOption({ label: 'Décor Store' });
  await expect(page.getByTestId('kpi-card-cost')).toBeVisible();
}

test('shows four KPI cards with values and comparisons', async ({ page, checkA11y }) => {
  await openDecorStore(page);
  for (const key of KPIS) {
    const card = page.getByTestId(`kpi-card-${key}`);
    await expect(card.getByTestId('kpi-value')).not.toBeEmpty();
    await expect(card.getByTestId('kpi-change')).toContainText(/previous|No previous data/);
  }
  await expect(page.getByTestId('kpi-card-cost').getByTestId('kpi-value')).toContainText('₹');
  await checkA11y();
});

test('the range ends at the last day with data and is kept in the URL', async ({ page }) => {
  await openDecorStore(page);
  const request = page.waitForRequest((r) => r.url().includes('/kpis') && r.url().includes('from=2026-02-01'));
  await page.getByTestId('range-select').selectOption('14');
  const sent = await request;
  expect(sent.url()).toContain('to=2026-02-14');
  await expect(page).toHaveURL(/range=14/);
});

test('campaign table lists the account campaigns and follows the account switcher', async ({ page }) => {
  await openDecorStore(page);
  const rows = page.getByTestId('campaign-table').getByTestId('campaign-row');
  await expect(rows).toHaveCount(3);
  await expect(page.getByTestId('campaign-table')).toContainText('Campaign X');
  await page.getByTestId('account-switcher').selectOption({ label: 'Client B Fitness' });
  await expect(page.getByTestId('campaign-table')).toContainText('Search - Memberships');
  await expect(page.getByTestId('campaign-table')).not.toContainText('Campaign X');
});

test('campaign table can be sorted with the keyboard', async ({ page }) => {
  await openDecorStore(page);
  const button = page.getByTestId('campaign-sort-cost');
  await button.focus();
  await page.keyboard.press('Enter');
  const header = page.locator('th', { has: button });
  await expect(header).toHaveAttribute('aria-sort', /ascending|descending/);
});

test('undefined cost per conversion shows a dash', async ({ page }) => {
  await page.route('**/api/v1/accounts/*/kpis**', async (route) => {
    const response = await route.fetch();
    const body = await response.json();
    for (const kpi of body.kpis) {
      if (kpi.key === 'cpa') { kpi.value = null; kpi.value_display = '—'; kpi.change_pct = null; }
    }
    await route.fulfill({ response, json: body });
  });
  await openDecorStore(page);
  await expect(page.getByTestId('kpi-card-cpa').getByTestId('kpi-value')).toHaveText('—');
});

test('latest open alerts are listed with severity', async ({ page }) => {
  await openDecorStore(page);
  const items = page.getByTestId('latest-alerts').getByTestId('latest-alert');
  await expect(items.first()).toBeVisible();
  await expect(page.getByTestId('latest-alerts')).toContainText(/Critical|Warning|Info/);
});
```

### 5.2 Additional tests you must write (unit)

- `kpi-card.spec.ts`: renders `—`, "better"/"worse"/"No previous data" wording.
- `campaign-table.spec.ts`: sorting by each column both ways; empty state.
- `date-range.spec.ts`: 7/14/30-day ranges ending at a given date.
- `overview-page.spec.ts`: requests use the selected account and range.

## 6. Verify script — create exactly

`scripts/verify/pr-14.sh`

```bash
#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-14 verification =="

step "stack up" make up
for _ in $(seq 1 120); do curl -fsS "$WEB_BASE" >/dev/null 2>&1 && curl -fsS "$API_BASE/health" >/dev/null 2>&1 && break; sleep 1; done
stack_up
step "migrate" make migrate
step "lint" make lint
step "all unit + integration tests" make test
step "E2E: shell + overview" bash -c "cd frontend && npx playwright test -c e2e/playwright.config.ts tests/shell.spec.ts tests/overview.spec.ts"
step "frontend build within budget" bash -c "cd frontend && npm run build"

echo "All PR-14 checks passed."
```

## 7. Manual checks before merge

| # | Check | Expected |
| --- | --- | --- |
| 1 | `bash scripts/verify/pr-14.sh` | All PASS |
| 2 | Compare the Spend card with `curl …/kpis` for the same range | Same value |
| 3 | Narrow the window to 360 px | Cards stack; table scrolls horizontally without breaking the page |

## 8. PR description (paste)

> **PR-14 — Overview page.** KPI cards with accessible comparisons, range ending at the last data day, sortable campaign table, latest alerts. Linked: AN-052; closes AC-20.1, AC-20.2 (UI). Tested: `bash scripts/verify/pr-14.sh` all PASS. Locked test changes: none.

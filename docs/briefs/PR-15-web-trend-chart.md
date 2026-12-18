# PR-15 — Campaign page with trend chart and baseline band

| Field | Value |
| --- | --- |
| Milestone | M4 MVP dashboard |
| Branch | `web/trend-chart` |
| Backlog | AN-050 (closes OD3), AN-053 |
| Stories / requirements | US-21; FR-13; NFR-10 |
| Depends on | PR-13 (PR-14 merged is assumed for the campaign links) |
| Size | L |

## 1. Goal

Show how unusual a day really is: daily values, the baseline line, a shaded normal range, clearly marked anomaly days, an accessible list of anomalies, and a table view of the same data.

## 2. Context

`GET /campaigns/{id}` and `GET /campaigns/{id}/series` exist. **First decide OD3 (chart library)** using the criteria in `docs/planning/decision-log.md` (shaded band + markers, accessibility, bundle size, Angular compatibility, licence) and record the result there.

## 3. Files

**Add**

| File | Responsibility |
| --- | --- |
| `frontend/src/app/shared/components/trend-chart/chart-adapter.ts` | The **only** file importing the chart library; maps the series response to library options (value line, baseline line, band between `band_low` and `band_high`, anomaly points with a distinct shape and colour, gaps for missing days) |
| `frontend/src/app/shared/components/trend-chart/trend-chart.ts/.html/.css` | Chart container `data-testid="trend-chart"` with `role="img"` and an `aria-label` summary (e.g. "Spend for Campaign X, 2 unusual days"); below it, a list `data-testid="anomaly-markers"` of `<button data-testid="anomaly-marker">` per anomaly, text like `▲ Critical spike on 25 Jan 2026`; clicking a button (or the point in the chart) emits `anomalySelected(alertId)` |
| `frontend/src/app/shared/components/trend-chart/trend-chart-table.ts/.html` | `<table data-testid="chart-table">` with caption; rows `data-testid="chart-table-row"` and `data-date="YYYY-MM-DD"`; columns Date, Value, Usual, Normal range, Unusual (severity text or empty) |
| `frontend/src/app/features/campaign/campaign-page.ts/.html/.css` | Header `data-testid="campaign-header"` (campaign name + account), `<select data-testid="metric-select">` (values `cost, clicks, impressions, ctr, cpc, conversions, cvr, cpa` with labels Spend, Clicks, Impressions, Click-through rate, Cost per click, Conversions, Conversion rate, Cost per conversion), chart, toggle `<button data-testid="chart-table-toggle" aria-pressed>` "Show as table"/"Show as chart", learning state `data-testid="learning-state"` ("Learning normal range — n of 7 days") when no point has a baseline |
| `frontend/src/app/features/campaign/campaign.routes.ts` | `/campaigns/:id` (`metric` query parameter, default `cost`) |
| Unit specs | `chart-adapter.spec.ts`, `trend-chart.spec.ts`, `campaign-page.spec.ts` (§5.2) |
| `frontend/e2e/tests/campaign.spec.ts` | **Locked, §5.1** |
| `scripts/verify/pr-15.sh` | **Exact, §6** |

**Behaviour**

- Range: **60 days ending at the account's `last_data_date`**.
- `anomalySelected(alertId)` navigates to `/alerts/{alertId}` (the detail page arrives in PR-16; until then a placeholder route is fine).

**Modify**

| File | Change |
| --- | --- |
| `frontend/package.json` | Chart library dependency |
| `frontend/src/app/app.routes.ts` | Campaign route (lazy) |
| `docs/planning/decision-log.md` | **Close OD3**: chosen library, criteria results, bundle impact |
| `CHANGELOG.md` | Unreleased: "Campaign page with trend chart, baseline band and table view" |

## 4. Implementation notes

- Lazy-load the chart library with the campaign route so the initial bundle stays within budget.
- Anomaly colour is never the only cue: shape differs and the button list carries text.

## 5. Tests

### 5.1 Locked E2E test — create exactly, never edit

`frontend/e2e/tests/campaign.spec.ts`

```ts
import type { Page } from '@playwright/test';
import { expect, test } from '../support/fixtures';

async function openCampaignX(page: Page) {
  await page.goto('/overview');
  await page.getByTestId('account-switcher').selectOption({ label: 'Décor Store' });
  await page.getByTestId('campaign-row').filter({ hasText: 'Campaign X' }).getByTestId('campaign-link').click();
  await expect(page).toHaveURL(/\/campaigns\/[0-9a-f-]{36}/);
  await expect(page.getByTestId('campaign-header')).toContainText('Campaign X');
  await expect(page.getByTestId('trend-chart')).toBeVisible();
}

test('campaign page shows the chart and the planted spike as a marker', async ({ page, checkA11y }) => {
  await openCampaignX(page);
  await expect(page.getByTestId('metric-select')).toHaveValue('cost');
  const marker = page.getByTestId('anomaly-marker').filter({ hasText: '25 Jan 2026' });
  await expect(marker).toBeVisible();
  await expect(marker).toContainText('Critical');
  await checkA11y();
});

test('changing the metric updates the URL and the request', async ({ page }) => {
  await openCampaignX(page);
  const request = page.waitForRequest((r) => r.url().includes('/series') && r.url().includes('metric=clicks'));
  await page.getByTestId('metric-select').selectOption('clicks');
  await request;
  await expect(page).toHaveURL(/metric=clicks/);
});

test('the table view carries the same data', async ({ page }) => {
  await openCampaignX(page);
  await page.getByTestId('chart-table-toggle').click();
  await expect(page.getByTestId('chart-table-toggle')).toHaveAttribute('aria-pressed', 'true');
  const rows = page.getByTestId('chart-table').getByTestId('chart-table-row');
  await expect(rows).toHaveCount(45);
  await expect(page.locator('[data-testid="chart-table-row"][data-date="2026-01-25"]')).toContainText('Critical');
});

test('a campaign without enough history shows the learning state', async ({ page }) => {
  await page.route('**/api/v1/campaigns/*/series**', async (route) => {
    const response = await route.fetch();
    const body = await response.json();
    body.points = body.points.slice(0, 5).map((p: Record<string, unknown>) => ({
      ...p, baseline: null, band_low: null, band_high: null, anomaly: null,
    }));
    await route.fulfill({ response, json: body });
  });
  await openCampaignX(page);
  await expect(page.getByTestId('learning-state')).toContainText('Learning normal range');
});
```

### 5.2 Additional tests you must write (unit)

- `chart-adapter.spec.ts`: band built from `band_low/high`; `null` baseline → no band segment; anomaly points flagged with severity; missing days become gaps.
- `trend-chart.spec.ts`: marker buttons emit `anomalySelected` with the alert ID; `aria-label` summary counts unusual days.
- `campaign-page.spec.ts`: metric select ↔ URL; toggle switches views.

## 6. Verify script — create exactly

`scripts/verify/pr-15.sh`

```bash
#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-15 verification =="

step "stack up" make up
for _ in $(seq 1 120); do curl -fsS "$WEB_BASE" >/dev/null 2>&1 && curl -fsS "$API_BASE/health" >/dev/null 2>&1 && break; sleep 1; done
stack_up
step "migrate" make migrate
step "lint" make lint
step "all unit + integration tests" make test
step "E2E: shell + overview + campaign" bash -c "cd frontend && npx playwright test -c e2e/playwright.config.ts tests/shell.spec.ts tests/overview.spec.ts tests/campaign.spec.ts"
step "frontend build within budget" bash -c "cd frontend && npm run build"
grep -q "OD3" docs/planning/decision-log.md && grep -qiE "OD3.*(closed|decided|accepted)" docs/planning/decision-log.md \
  && pass "OD3 recorded as decided" || fail "close OD3 in docs/planning/decision-log.md"
imports="$(grep -rlE "from '(echarts|chart\.js|d3)" frontend/src/app | grep -v chart-adapter.ts || true)"
[ -z "$imports" ] && pass "chart library imported only in chart-adapter.ts" || fail "chart library imported elsewhere: $imports"

echo "All PR-15 checks passed."
```

## 7. Manual checks before merge

| # | Check | Expected |
| --- | --- | --- |
| 1 | `bash scripts/verify/pr-15.sh` | All PASS |
| 2 | Look at Campaign X spend | Spike on 25 Jan well above the shaded band |
| 3 | Screen reader on the chart | Reads the summary label and the marker list |

## 8. PR description (paste)

> **PR-15 — Trend chart.** Campaign page with metric selector, value/baseline/band chart, accessible anomaly marker list, table view, learning state; OD3 decided. Linked: AN-050, AN-053; closes AC-21.1, AC-21.3. Tested: `bash scripts/verify/pr-15.sh` all PASS. Locked test changes: none.

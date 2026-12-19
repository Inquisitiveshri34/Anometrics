import type { Page } from '@playwright/test';
import { expect, test } from '../support/fixtures';

async function openCampaignX(page: Page) {
  await page.goto('/overview');
  await page.getByTestId('account-switcher').selectOption({ label: 'Décor Store' });
  await page
    .getByTestId('campaign-row')
    .filter({ hasText: 'Campaign X' })
    .getByTestId('campaign-link')
    .click();
  await expect(page).toHaveURL(/\/campaigns\/[0-9a-f-]{36}/);
  await expect(page.getByTestId('campaign-header')).toContainText('Campaign X');
  await expect(page.getByTestId('trend-chart')).toBeVisible();
}

test('campaign page shows the chart and the planted spike as a marker', async ({
  page,
  checkA11y,
}) => {
  await openCampaignX(page);
  await expect(page.getByTestId('metric-select')).toHaveValue('cost');
  const marker = page.getByTestId('anomaly-marker').filter({ hasText: '25 Jan 2026' });
  await expect(marker).toBeVisible();
  await expect(marker).toContainText('Critical');
  await checkA11y();
});

test('changing the metric updates the URL and the request', async ({ page }) => {
  await openCampaignX(page);
  const request = page.waitForRequest(
    (r) => r.url().includes('/series') && r.url().includes('metric=clicks'),
  );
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
  await expect(
    page.locator('[data-testid="chart-table-row"][data-date="2026-01-25"]'),
  ).toContainText('Critical');
});

test('a campaign without enough history shows the learning state', async ({ page }) => {
  await page.route('**/api/v1/campaigns/*/series**', async (route) => {
    const response = await route.fetch();
    const body = await response.json();
    body.points = body.points.slice(0, 5).map((p: Record<string, unknown>) => ({
      ...p,
      baseline: null,
      band_low: null,
      band_high: null,
      anomaly: null,
    }));
    await route.fulfill({ response, json: body });
  });
  await openCampaignX(page);
  await expect(page.getByTestId('learning-state')).toContainText('Learning normal range');
});

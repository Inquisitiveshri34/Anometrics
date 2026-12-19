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
  await expect(page.getByTestId('trend-chart')).toBeVisible();
}

test('E2E-02: the spike marker opens an alert detail that explains it', async ({
  page,
  checkA11y,
}) => {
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
  for (const severity of await rows.evaluateAll((els) =>
    els.map((e) => e.getAttribute('data-severity')),
  )) {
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

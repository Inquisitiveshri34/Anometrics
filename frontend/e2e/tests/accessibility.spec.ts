import type { Page } from '@playwright/test';
import { expect, test } from '../support/fixtures';

async function tabTo(page: Page, testId: string, max = 80) {
  for (let i = 0; i < max; i++) {
    await page.keyboard.press('Tab');
    const focused = await page.evaluate(() => document.activeElement?.getAttribute('data-testid'));
    if (focused === testId) return;
  }
  throw new Error(`could not reach ${testId} with the keyboard`);
}

test('E2E-12: an alert can be acknowledged with the keyboard only', async ({ page }) => {
  await page.goto('/alerts?severity=critical&status=open');
  await expect(page.getByTestId('alert-row').first()).toBeVisible();
  await tabTo(page, 'alert-link');
  await page.keyboard.press('Enter');
  await expect(page).toHaveURL(/\/alerts\/[0-9a-f-]{36}/);
  await tabTo(page, 'status-acknowledge');
  await page.keyboard.press('Enter');
  await expect(page.getByTestId('status-note')).toBeFocused();
  await page.keyboard.type('Checked with the keyboard');
  await tabTo(page, 'status-confirm');
  await page.keyboard.press('Enter');
  await expect(page.getByTestId('alert-status')).toContainText('Acknowledged');
});

test('E2E-13: the chart table toggle works with the keyboard', async ({ page, checkA11y }) => {
  await page.goto('/overview');
  await page.getByTestId('account-switcher').selectOption({ label: 'Décor Store' });
  await page.getByTestId('campaign-row').filter({ hasText: 'Campaign X' }).getByTestId('campaign-link').click();
  await page.getByTestId('chart-table-toggle').focus();
  await page.keyboard.press('Space');
  await expect(page.getByTestId('chart-table')).toBeVisible();
  await checkA11y();
});

test('core pages have no serious accessibility violations', async ({ page, checkA11y }) => {
  for (const path of ['/overview', '/alerts', '/settings', '/jobs']) {
    await page.goto(path);
    await page.waitForLoadState('networkidle');
    await checkA11y();
  }
  await page.goto('/alerts?severity=critical');
  await page.getByTestId('alert-row').first().getByTestId('alert-link').click();
  await expect(page.getByTestId('alert-headline')).toBeVisible();
  await checkA11y();
});

test.describe('signed out', () => {
  test.use({ loginAs: null });
  test('the login page is accessible', async ({ page, checkA11y }) => {
    await page.goto('/login');
    await checkA11y();
  });
});

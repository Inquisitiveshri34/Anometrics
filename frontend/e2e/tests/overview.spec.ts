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
  const request = page.waitForRequest(
    (r) => r.url().includes('/kpis') && r.url().includes('from=2026-02-01'),
  );
  await page.getByTestId('range-select').selectOption('14');
  const sent = await request;
  expect(sent.url()).toContain('to=2026-02-14');
  await expect(page).toHaveURL(/range=14/);
});

test('campaign table lists the account campaigns and follows the account switcher', async ({
  page,
}) => {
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
      if (kpi.key === 'cpa') {
        kpi.value = null;
        kpi.value_display = '—';
        kpi.change_pct = null;
      }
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

import { expect, test } from '../support/fixtures';

test('shell shows the product, navigation and the demo accounts', async ({ page, checkA11y }) => {
  await page.goto('/');
  await expect(page).toHaveURL(/\/overview/);
  await expect(page.getByTestId('app-title')).toContainText('Anometrics');
  await expect(page.getByTestId('nav-overview')).toBeVisible();
  await expect(page.getByTestId('nav-alerts')).toBeVisible();
  await expect(page.getByTestId('account-switcher').locator('option')).toHaveText([
    'Client B Fitness',
    'Décor Store',
  ]);
  await checkA11y();
});

test('choosing an account is kept in the URL', async ({ page }) => {
  await page.goto('/overview');
  await page.getByTestId('account-switcher').selectOption({ label: 'Décor Store' });
  await expect(page).toHaveURL(/account=[0-9a-f-]{36}/);
  await page.reload();
  await expect(page.getByTestId('account-switcher')).toHaveValue(/[0-9a-f-]{36}/);
  const selected = page.getByTestId('account-switcher').locator('option:checked');
  await expect(selected).toHaveText('Décor Store');
});

test('the first Tab focuses the skip link, which moves focus to the main content', async ({
  page,
}) => {
  await page.goto('/overview');
  await expect(page.getByTestId('skip-link')).toBeAttached();
  await page.keyboard.press('Tab');
  await expect(page.getByTestId('skip-link')).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(page.getByTestId('main-content')).toBeFocused();
});

test('API errors appear as readable toasts', async ({ page }) => {
  await page.route('**/api/v1/accounts**', (route) =>
    route.fulfill({
      status: 500,
      contentType: 'application/problem+json',
      body: JSON.stringify({
        title: 'Server error',
        detail: 'Something went wrong on our side.',
        status: 500,
        code: 'INTERNAL_ERROR',
      }),
    }),
  );
  await page.goto('/overview');
  await expect(page.getByTestId('toast')).toContainText('Something went wrong on our side.');
});

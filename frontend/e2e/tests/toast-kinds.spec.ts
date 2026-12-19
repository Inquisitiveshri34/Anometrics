import { expect, test } from '../support/fixtures';

test('success toasts use role=status and error toasts keep role=alert', async ({
  page,
  checkA11y,
}) => {
  await page.goto('/settings');
  await page.getByTestId('account-switcher').selectOption({ label: 'Décor Store' });
  await expect(page.getByTestId('settings-page')).toBeVisible();
  await expect(page.getByTestId('setting-threshold')).toBeVisible();

  // Saving unchanged values still succeeds (no history rows are written).
  await page.getByTestId('settings-save').click();
  const success = page.getByTestId('toast');
  await expect(success).toContainText('Settings saved');
  await expect(success).toHaveAttribute('role', 'status');
  await checkA11y();
});

test('an error toast keeps role=alert', async ({ page }) => {
  await page.goto('/settings');
  await page.getByTestId('account-switcher').selectOption({ label: 'Décor Store' });
  await expect(page.getByTestId('setting-threshold')).toBeVisible();
  await page.route('**/api/v1/accounts/*/settings', (route) =>
    route.request().method() === 'PUT'
      ? route.fulfill({ status: 500, contentType: 'application/problem+json', body: '{}' })
      : route.continue(),
  );
  await page.getByTestId('settings-save').click();
  const error = page.getByTestId('toast');
  await expect(error).toContainText('Could not save the settings');
  await expect(error).toHaveAttribute('role', 'alert');
});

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

test('a failed settings save shows exactly one error toast', async ({ page }) => {
  await page.goto('/settings');
  await page.getByTestId('account-switcher').selectOption({ label: 'Décor Store' });
  await expect(page.getByTestId('setting-threshold')).toBeVisible();
  await page.route('**/api/v1/accounts/*/settings', (route) =>
    route.request().method() === 'PUT'
      ? route.fulfill({ status: 500, contentType: 'application/problem+json', body: '{}' })
      : route.continue(),
  );
  await page.getByTestId('settings-save').click();
  const toast = page.getByTestId('toast');
  await expect(toast).toHaveCount(1);
  await expect(toast).toContainText('Could not save the settings. Try again.');
  await expect(toast).toHaveAttribute('role', 'alert');
});

test('a failed mute shows exactly one error toast', async ({ page }) => {
  await page.goto('/alerts?severity=critical');
  await page.getByTestId('alert-row').first().getByTestId('alert-link').click();
  await expect(page.getByTestId('mute-button')).toBeVisible();
  await page.route('**/api/v1/campaigns/*/mutes', (route) =>
    route.request().method() === 'POST'
      ? route.fulfill({ status: 500, contentType: 'application/problem+json', body: '{}' })
      : route.continue(),
  );
  await page.getByTestId('mute-button').click();
  await page.getByTestId('mute-confirm').click();
  const toast = page.getByTestId('toast');
  await expect(toast).toHaveCount(1);
  await expect(toast).toContainText('Could not mute the campaign. Try again.');
  await expect(toast).toHaveAttribute('role', 'alert');
});

test('a rejected status change shows the server detail in exactly one toast', async ({ page }) => {
  await page.goto('/alerts?severity=critical&status=open');
  await page.getByTestId('alert-row').first().getByTestId('alert-link').click();
  await expect(page.getByTestId('status-acknowledge')).toBeVisible();
  await page.route('**/api/v1/alerts/*', (route) =>
    route.request().method() === 'PATCH'
      ? route.fulfill({
          status: 409,
          contentType: 'application/problem+json',
          body: JSON.stringify({
            code: 'INVALID_STATUS_TRANSITION',
            title: 'That status change is not allowed',
            detail: 'This alert was already closed by someone else.',
          }),
        })
      : route.continue(),
  );
  await page.getByTestId('status-acknowledge').click();
  await page.getByTestId('status-confirm').click();
  const toast = page.getByTestId('toast');
  await expect(toast).toHaveCount(1);
  await expect(toast).toContainText('This alert was already closed by someone else.');
  await expect(toast).toHaveAttribute('role', 'alert');
});

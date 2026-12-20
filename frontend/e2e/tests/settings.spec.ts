import { expect, test } from '../support/fixtures';

test('E2E-06: settings are validated, saved, kept and audited', async ({ page, checkA11y }) => {
  await page.goto('/settings');
  await page.getByTestId('account-switcher').selectOption({ label: 'Décor Store' });
  await expect(page.getByTestId('settings-page')).toBeVisible();
  await checkA11y();

  await page.getByTestId('setting-threshold').fill('9');
  await page.getByTestId('settings-save').click();
  await expect(page.getByTestId('field-error-threshold')).toContainText('Threshold must be between 2.0 and 5.0');

  await page.getByTestId('setting-method').selectOption('mad');
  await page.getByTestId('setting-window').fill('28');
  await page.getByTestId('setting-threshold').fill('3.0');
  await page.getByTestId('settings-save').click();
  await expect(page.getByTestId('toast')).toContainText('Settings saved');

  await page.reload();
  await expect(page.getByTestId('setting-method')).toHaveValue('mad');
  await expect(page.getByTestId('setting-window')).toHaveValue('28');
  await expect(page.getByTestId('setting-threshold')).toHaveValue('3.0');
  await expect(page.getByTestId('settings-history')).toContainText('threshold');
  await expect(page.getByTestId('settings-history').getByTestId('history-row').first()).toContainText('sana@example.com');
});

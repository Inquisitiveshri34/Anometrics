import { expect, test } from '../support/fixtures';

test('E2E-04: acknowledging with a note updates status and history', async ({
  page,
  checkA11y,
}) => {
  await page.goto('/alerts?severity=critical&status=open');
  await page.getByTestId('alert-row').first().getByTestId('alert-link').click();
  await page.getByTestId('status-acknowledge').click();
  await page.getByTestId('status-note').fill('Budget fixed in Google Ads');
  await page.getByTestId('status-confirm').click();
  await expect(page.getByTestId('alert-status')).toContainText('Acknowledged');
  await expect(page.getByTestId('alert-events')).toContainText('Budget fixed in Google Ads');
  await expect(page.getByTestId('status-acknowledge')).toHaveCount(0);
  await checkA11y();
});

test('E2E-05: a campaign can be muted for three days', async ({ page }) => {
  await page.goto('/alerts?severity=critical');
  await page.getByTestId('alert-row').first().getByTestId('alert-link').click();
  await page.getByTestId('mute-button').click();
  await page.getByTestId('mute-days').selectOption('3');
  await page.getByTestId('mute-reason').fill('Sale launch');
  await page.getByTestId('mute-confirm').click();
  await expect(page.getByTestId('muted-label')).toContainText('Muted until');
});

test.describe('as meera', () => {
  test.use({ loginAs: 'meera' });

  test('E2E-08: opening a notification lowers the unread count', async ({ page }) => {
    await page.goto('/overview');
    const badge = page.getByTestId('unread-badge');
    await expect(badge).toBeVisible();
    const before = Number(await badge.innerText());
    expect(before).toBeGreaterThan(0);
    await page.getByTestId('notifications-button').click();
    await page.getByTestId('notifications-panel').getByTestId('notification-item').first().click();
    await expect(page).toHaveURL(/\/alerts\/[0-9a-f-]{36}/);
    await expect(badge).toHaveText(String(before - 1));
  });
});

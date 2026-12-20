import { expect, test } from '../support/fixtures';

test('E2E-07: a failed update shows a banner that links to the jobs page', async ({ page, checkA11y }) => {
  await page.route('**/api/v1/status', (route) =>
    route.fulfill({
      json: {
        data_stale: true,
        reason: 'last_run_failed',
        message: 'Data may be out of date: last update failed at 06:32 on 17 Dec 2026.',
        last_success_at: '2026-12-16T01:04:10Z',
        latest_run: { id: '00000000-0000-0000-0000-000000000001', status: 'failed', error_code: 'AUTH_FAILED' },
      },
    }),
  );
  await page.goto('/overview');
  const banner = page.getByTestId('stale-banner');
  await expect(banner).toContainText('Data may be out of date: last update failed at 06:32');
  await banner.getByRole('link').click();
  await expect(page).toHaveURL(/\/jobs/);
  await expect(page.getByTestId('jobs-page')).toBeVisible();
  await checkA11y();
});

test('the jobs page lists recent runs and there is no banner when data is fresh', async ({ page }) => {
  await page.goto('/jobs');
  await expect(page.getByTestId('job-row').first()).toBeVisible();
  await expect(page.locator('[data-testid="job-row"][data-status="succeeded"]').first()).toBeVisible();
  await expect(page.getByTestId('stale-banner')).toHaveCount(0);
});

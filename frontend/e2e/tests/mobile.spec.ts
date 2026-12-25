import { expect, test } from '../support/fixtures';

test.use({ viewport: { width: 360, height: 740 } });

test('E2E-14: on a 360 px phone the alert detail is readable and actionable', async ({ page }) => {
  await page.goto('/alerts?severity=critical');
  await page.getByTestId('alert-row').first().getByTestId('alert-link').click();
  await expect(page.getByTestId('alert-headline')).toBeVisible();
  await expect(page.getByTestId('alert-what-to-check')).toBeVisible();
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflow).toBeLessThanOrEqual(1);
  const action = page.getByTestId('mute-button');
  await action.scrollIntoViewIfNeeded();
  await expect(action).toBeInViewport();
});

test('the overview fits a phone screen', async ({ page }) => {
  await page.goto('/overview');
  await expect(page.getByTestId('kpi-card-cost')).toBeVisible();
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflow).toBeLessThanOrEqual(1);
});

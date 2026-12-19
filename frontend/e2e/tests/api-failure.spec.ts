import { expect, test } from '../support/fixtures';

const failures = [
  {
    name: 'a network failure',
    handle: (route: import('@playwright/test').Route) => route.abort('failed'),
  },
  {
    name: 'a 503 with a non-JSON body',
    handle: (route: import('@playwright/test').Route) =>
      route.fulfill({ status: 503, contentType: 'text/plain', body: 'Service Unavailable' }),
  },
  {
    name: 'a 502 with an empty body',
    handle: (route: import('@playwright/test').Route) =>
      route.fulfill({ status: 502, contentType: 'text/plain', body: '' }),
  },
];

for (const failure of failures) {
  test(`${failure.name} shows a generic alert toast and a disabled account switcher`, async ({
    page,
    checkA11y,
  }) => {
    await page.route('**/api/v1/**', failure.handle);
    await page.goto('/overview');

    const toast = page.getByTestId('toast');
    await expect(toast).toContainText('Something went wrong.');
    await expect(toast).toHaveAttribute('role', 'alert');

    const switcher = page.getByTestId('account-switcher');
    await expect(switcher).toBeDisabled();
    await expect(switcher.locator('option')).toHaveText(['Accounts unavailable']);
    await checkA11y();
  });
}

test('a problem+json error still shows its detail', async ({ page }) => {
  await page.route('**/api/v1/**', (route) =>
    route.fulfill({
      status: 503,
      contentType: 'application/problem+json',
      body: JSON.stringify({
        title: 'Unavailable',
        detail: 'Maintenance in progress.',
        status: 503,
      }),
    }),
  );
  await page.goto('/overview');
  await expect(page.getByTestId('toast')).toContainText('Maintenance in progress.');
});

test('an error toast stays visible for at least eight seconds unless dismissed', async ({
  page,
}) => {
  await page.clock.install();
  await page.route('**/api/v1/**', (route) => route.abort('failed'));
  await page.goto('/overview');
  const toast = page.getByTestId('toast');
  await expect(toast).toBeVisible();
  await page.clock.runFor(8_000);
  await expect(toast).toBeVisible();
  await page.clock.runFor(3_000);
  await expect(toast).toHaveCount(0);

  await page.reload();
  await expect(toast).toBeVisible();
  await toast.getByRole('button', { name: 'Dismiss' }).click();
  await expect(toast).toHaveCount(0);
});

for (const viewport of [
  { name: 'desktop', width: 1280, height: 800 },
  { name: 'mobile', width: 375, height: 667 },
]) {
  test(`the error toast covers neither the header nor the content (${viewport.name})`, async ({
    page,
  }) => {
    await page.setViewportSize({ width: viewport.width, height: viewport.height });
    await page.route('**/api/v1/**', (route) => route.abort('failed'));
    await page.goto('/overview');
    const toast = page.getByTestId('toast');
    await expect(toast).toBeVisible();

    const box = async (id: string) => {
      const b = await page.getByTestId(id).boundingBox();
      if (!b) throw new Error(`${id} has no box`);
      return b;
    };
    const t = await box('toast');
    const header = await page.locator('header').boundingBox();
    const main = await box('main-content');
    if (!header) throw new Error('no header box');

    expect(t.y).toBeGreaterThanOrEqual(header.y + header.height);
    expect(t.y + t.height).toBeLessThanOrEqual(main.y + 0.5);
    expect(t.x + t.width).toBeLessThanOrEqual(viewport.width);
    // The switcher is still clickable (not covered).
    await expect(page.getByTestId('account-switcher')).toBeVisible();
    await expect(page.getByTestId('nav-alerts')).toBeVisible();
  });
}

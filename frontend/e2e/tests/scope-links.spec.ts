import { authHeader } from '../support/api';
import { DEMO_PASSWORD, expect, test, type DemoUser } from '../support/fixtures';
import type { Page } from '@playwright/test';

// Opening a link that belongs to another user's account must show "not found", keep the user
// signed in and ignore a foreign ?account= value.
test.use({ loginAs: null });

async function signIn(page: Page, user: DemoUser): Promise<void> {
  await page.getByTestId('login-email').fill(`${user}@example.com`);
  await page.getByTestId('login-password').fill(DEMO_PASSWORD);
  await page.getByTestId('login-submit').click();
  await expect(page).toHaveURL(/\/overview/);
}

for (const withAccountParam of [true, false]) {
  test(`another user's alert link shows not found and keeps meera signed in (${
    withAccountParam ? 'with' : 'without'
  } ?account=)`, async ({ page, playwright }) => {
    // Arjun's alert and account, as arjun sees them.
    const api = await playwright.request.newContext({ baseURL: test.info().project.use.baseURL });
    const headers = await authHeader(api, 'arjun');
    const accounts = await (await api.get('/api/v1/accounts', { headers })).json();
    const foreignAccountId = accounts.items[0].id as string;
    const alerts = await (await api.get('/api/v1/alerts', { headers })).json();
    const foreignAlertId = alerts.items[0].id as string;
    await api.dispose();
    const link = `/alerts/${foreignAlertId}${withAccountParam ? `?account=${foreignAccountId}` : ''}`;

    // Arjun signs in and out in the browser, then meera signs in.
    await page.goto('/login');
    await expect(page.getByTestId('login-email')).toBeVisible();
    await signIn(page, 'arjun');
    await page.getByTestId('user-menu').click();
    await page.getByTestId('logout').click();
    await expect(page).toHaveURL(/\/login/);
    await expect(page.getByTestId('login-email')).toBeVisible();
    await signIn(page, 'meera');

    const statuses: number[] = [];
    page.on('response', (r) => {
      if (r.url().includes('/api/v1/')) statuses.push(r.status());
    });
    await page.goto(link); // like pasting the copied URL

    await expect(page.getByTestId('not-found')).toBeVisible();
    await expect(page.getByTestId('toast')).toHaveCount(0); // the page says it; no extra toast
    await expect(page).toHaveURL(new RegExp(`/alerts/${foreignAlertId}`));
    await expect(page).not.toHaveURL(/\/login/);
    await expect(page.getByTestId('user-menu')).toHaveText('meera@example.com');
    await expect(page.getByTestId('account-switcher').locator('option')).toHaveText([
      'Décor Store',
    ]);
    await expect(page).not.toHaveURL(new RegExp(foreignAccountId)); // the foreign id is dropped
    expect(statuses).not.toContain(401);
    expect(statuses).not.toContain(403);
    expect(statuses).toContain(404);

    // Still signed in: a normal page loads.
    await page.getByTestId('nav-overview').click();
    await expect(page.getByTestId('kpi-card-cost')).toBeVisible();
  });
}

test.describe('as meera', () => {
  test.use({ loginAs: 'meera' });

  test("another user's campaign link shows only the not-found page, without a toast", async ({
    page,
    playwright,
  }) => {
    const api = await playwright.request.newContext({ baseURL: test.info().project.use.baseURL });
    const headers = await authHeader(api, 'arjun');
    const accounts = await (await api.get('/api/v1/accounts', { headers })).json();
    const campaigns = await (
      await api.get(`/api/v1/accounts/${accounts.items[0].id}/campaigns`, { headers })
    ).json();
    const foreignCampaignId = campaigns.items[0].id as string;
    await api.dispose();

    await page.goto(`/campaigns/${foreignCampaignId}`);
    await expect(page.getByTestId('not-found')).toBeVisible();
    await expect(page.getByTestId('toast')).toHaveCount(0);
    await expect(page.getByTestId('user-menu')).toHaveText('meera@example.com');
  });

  test('a server error on an alert still shows the error toast', async ({ page }) => {
    await page.route('**/api/v1/alerts/*', (route) =>
      route.fulfill({
        status: 500,
        contentType: 'application/problem+json',
        body: JSON.stringify({ title: 'Boom', detail: 'Something broke.', status: 500 }),
      }),
    );
    await page.goto('/alerts/00000000-0000-0000-0000-000000000000');
    await expect(page.getByTestId('toast')).toContainText('Something broke.');
    await expect(page.getByTestId('not-found')).toHaveCount(0);
  });
});

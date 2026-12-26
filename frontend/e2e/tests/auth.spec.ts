import { DEMO_PASSWORD, expect, test } from '../support/fixtures';

test.describe('signed out', () => {
  test.use({ loginAs: null });

  test('E2E-01: logging in shows only the linked accounts', async ({ page, checkA11y }) => {
    await page.goto('/overview');
    await expect(page).toHaveURL(/\/login/);
    await checkA11y();
    await page.getByTestId('login-email').fill('meera@example.com');
    await page.getByTestId('login-password').fill(DEMO_PASSWORD);
    await page.getByTestId('login-submit').click();
    await expect(page).toHaveURL(/\/overview/);
    await expect(page.getByTestId('account-switcher').locator('option')).toHaveText([
      'Décor Store',
    ]);
  });

  test('a wrong password shows a clear message', async ({ page }) => {
    await page.goto('/login');
    await page.getByTestId('login-email').fill('meera@example.com');
    await page.getByTestId('login-password').fill('definitely-wrong');
    await page.getByTestId('login-submit').click();
    await expect(page.getByTestId('login-error')).toContainText('Email or password is incorrect');
  });
});

test('E2E-09: an expired access token is refreshed silently', async ({ page }) => {
  let failedOnce = false;
  await page.route('**/api/v1/accounts**', async (route) => {
    if (!failedOnce) {
      failedOnce = true;
      await route.fulfill({
        status: 401,
        contentType: 'application/problem+json',
        body: JSON.stringify({ title: 'Token expired', status: 401, code: 'TOKEN_EXPIRED' }),
      });
      return;
    }
    await route.continue();
  });
  await page.goto('/overview');
  await expect(page.getByTestId('kpi-card-cost')).toBeVisible();
  expect(failedOnce).toBe(true);
});

test('E2E-10: logging out protects the app again', async ({ page }) => {
  await page.goto('/overview');
  await page.getByTestId('user-menu').click();
  await page.getByTestId('logout').click();
  await expect(page).toHaveURL(/\/login/);
  await page.goto('/overview');
  await expect(page).toHaveURL(/\/login/);
});

test.describe('as meera', () => {
  test.use({ loginAs: 'meera' });

  test("E2E-11: another account's alert link shows not found", async ({ page, playwright }) => {
    const arjun = await playwright.request.newContext({ baseURL: test.info().project.use.baseURL });
    const login = await arjun.post('/api/v1/auth/login', {
      data: { email: 'arjun@example.com', password: DEMO_PASSWORD },
    });
    const token = (await login.json()).access_token as string;
    const alerts = await (
      await arjun.get('/api/v1/alerts', { headers: { Authorization: `Bearer ${token}` } })
    ).json();
    const foreignId = alerts.items[0].id as string;
    await arjun.dispose();

    await page.goto(`/alerts/${foreignId}`);
    await expect(page.getByTestId('not-found')).toBeVisible();
  });

  test('E2E-12: reloading three tabs together keeps every tab signed in', async ({
    context,
    page,
  }) => {
    const tabs = [page, await context.newPage(), await context.newPage()];
    for (const tab of tabs) {
      await tab.goto('/overview');
      await expect(tab.getByTestId('kpi-card-cost')).toBeVisible();
    }

    // Every tab refreshes on load; the lock makes them use the rotated cookie in turn.
    await Promise.all(tabs.map((tab) => tab.reload()));
    for (const tab of tabs) {
      await expect(tab.getByTestId('kpi-card-cost')).toBeVisible();
    }
  });
});

import { authHeader } from '../support/api';
import { expect, test } from '../support/fixtures';

async function decorStoreAlertId(
  request: import('@playwright/test').APIRequestContext,
  campaign?: string,
) {
  const response = await request.get('/api/v1/alerts?severity=critical&page_size=100', {
    headers: await authHeader(request),
  });
  const body = await response.json();
  const alert = body.items.find(
    (a: { account: { name: string }; campaign: { name: string } }) =>
      a.account.name === 'Décor Store' && (!campaign || a.campaign.name === campaign),
  );
  expect(alert, 'a critical Décor Store alert is seeded').toBeTruthy();
  return alert.id as string;
}

test('opening an alert by URL switches the header to the alert’s account', async ({
  page,
  request,
}) => {
  const id = await decorStoreAlertId(request);
  await page.goto('/overview');
  await page.getByTestId('account-switcher').selectOption({ label: 'Client B Fitness' });
  await expect(page.getByTestId('account-switcher').locator('option:checked')).toHaveText(
    'Client B Fitness',
  );

  await page.goto(`/alerts/${id}`);
  await expect(page.getByTestId('alert-headline')).toBeVisible();
  await expect(page.getByTestId('account-switcher').locator('option:checked')).toHaveText(
    'Décor Store',
  );
  await expect(page).toHaveURL(/account=[0-9a-f-]{36}/);

  await page.getByTestId('nav-overview').click();
  await expect(page.getByTestId('account-switcher').locator('option:checked')).toHaveText(
    'Décor Store',
  );
});

test('the anomaly table shows the spread each anomaly was scored with', async ({
  page,
  request,
}) => {
  const id = await decorStoreAlertId(request, 'Campaign X');
  await page.goto(`/alerts/${id}`);
  await expect(
    page.getByTestId('alert-anomalies').getByRole('columnheader', { name: 'Spread' }),
  ).toBeVisible();
  const rows = page.getByTestId('alert-anomaly-row');
  await expect(rows.first()).toBeVisible();
  for (const row of await rows.all()) {
    // Header cells are not <td>: Metric is the row header, Spread is the 4th data cell.
    await expect(row.locator('td').nth(3)).toHaveText(/\d/);
  }
  await expect(
    page.locator('[data-testid="alert-anomaly-row"][data-metric="cost"] td').nth(3),
  ).toContainText('₹');
});

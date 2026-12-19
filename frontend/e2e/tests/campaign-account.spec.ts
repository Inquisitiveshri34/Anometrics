import { authHeader } from '../support/api';
import { expect, test } from '../support/fixtures';

test('opening a campaign by URL switches the header to the campaign account', async ({
  page,
  request,
}) => {
  const headers = await authHeader(request);
  const accounts = await (await request.get('/api/v1/accounts', { headers })).json();
  const decor = accounts.items.find((a: { name: string }) => a.name === 'Décor Store');
  const campaigns = await (
    await request.get(`/api/v1/accounts/${decor.id}/campaigns`, { headers })
  ).json();
  const campaign = campaigns.items.find((c: { name: string }) => c.name === 'Campaign X');

  // Start on the other account, then open the Décor Store campaign directly.
  await page.goto('/overview');
  await page.getByTestId('account-switcher').selectOption({ label: 'Client B Fitness' });
  await expect(page.getByTestId('account-switcher').locator('option:checked')).toHaveText(
    'Client B Fitness',
  );
  await page.goto(`/campaigns/${campaign.id}`);

  await expect(page.getByTestId('campaign-header')).toContainText('Campaign X');
  await expect(page.getByTestId('account-switcher').locator('option:checked')).toHaveText(
    'Décor Store',
  );
  await expect(page).toHaveURL(new RegExp(`account=${decor.id}`));
  await expect(page.getByTestId('nav-overview')).toHaveAttribute(
    'href',
    new RegExp(`account=${decor.id}`),
  );
});

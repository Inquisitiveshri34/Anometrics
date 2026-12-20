import { expect, type APIRequestContext } from '@playwright/test';
import { DEMO_PASSWORD, type DemoUser } from './fixtures';

/** Logs in as a demo user over the API and returns the bearer header for authenticated calls. */
export async function authHeader(
  request: APIRequestContext,
  user: DemoUser = 'sana',
): Promise<{ Authorization: string }> {
  const response = await request.post('/api/v1/auth/login', {
    data: { email: `${user}@example.com`, password: DEMO_PASSWORD },
  });
  expect(response.ok(), `login as ${user} failed: ${response.status()}`).toBeTruthy();
  const { access_token: token } = (await response.json()) as { access_token: string };
  return { Authorization: `Bearer ${token}` };
}

export interface ForeignTargets {
  accountId: string;
  alertId: string;
  campaignId: string;
}

/**
 * An account, one of its alerts and one of its campaigns that `viewer` is NOT linked to, looked
 * up through the API as `owner`. It never relies on list order across accounts or on which alerts
 * other specs have acknowledged, muted or dismissed: the account is chosen as one the viewer cannot
 * see, and the alert and campaign are taken from that account only.
 */
export async function foreignTargets(
  request: APIRequestContext,
  viewer: DemoUser,
  owner: DemoUser,
): Promise<ForeignTargets> {
  const ownerHeaders = await authHeader(request, owner);
  const viewerHeaders = await authHeader(request, viewer);
  const viewerAccounts = (await (await request.get('/api/v1/accounts', { headers: viewerHeaders })).json()) as {
    items: { id: string }[];
  };
  const visibleToViewer = new Set(viewerAccounts.items.map((a) => a.id));
  const ownerAccounts = (await (await request.get('/api/v1/accounts', { headers: ownerHeaders })).json()) as {
    items: { id: string }[];
  };
  const foreign = ownerAccounts.items.filter((a) => !visibleToViewer.has(a.id));
  expect(foreign.length, `${owner} must have an account that ${viewer} cannot see`).toBeGreaterThan(0);

  for (const account of foreign) {
    const alerts = (await (
      await request.get(`/api/v1/alerts?account_id=${account.id}`, { headers: ownerHeaders })
    ).json()) as { items: { id: string }[] };
    const campaigns = (await (
      await request.get(`/api/v1/accounts/${account.id}/campaigns`, { headers: ownerHeaders })
    ).json()) as { items: { id: string }[] };
    if (alerts.items.length > 0 && campaigns.items.length > 0) {
      return { accountId: account.id, alertId: alerts.items[0].id, campaignId: campaigns.items[0].id };
    }
  }
  throw new Error(`no account of ${owner} that ${viewer} cannot see has both an alert and a campaign`);
}

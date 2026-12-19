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

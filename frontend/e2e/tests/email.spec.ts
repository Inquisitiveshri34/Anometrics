import { expect, test } from '../support/fixtures';

const MAILPIT = process.env['MAILPIT_BASE'] ?? 'http://localhost:8025';

test.use({ loginAs: 'meera' });

test('E2E-15: the alert email has the right subject and its link opens the alert', async ({ page, request }) => {
  const list = await (await request.get(`${MAILPIT}/api/v1/messages`)).json();
  const message = list.messages.find((m: { Subject: string }) => m.Subject.startsWith('[Critical] Campaign X: spend'));
  expect(message, 'no critical spend email for Campaign X in Mailpit').toBeTruthy();
  expect(message.To[0].Address).toBe('meera@example.com');

  const full = await (await request.get(`${MAILPIT}/api/v1/message/${message.ID}`)).json();
  const link = (full.Text as string).match(/http:\/\/localhost:4200\/alerts\/[0-9a-f-]{36}/)?.[0];
  expect(link).toBeTruthy();
  expect(full.Text).toContain('What to check');

  await page.goto(link!.replace('http://localhost:4200', ''));
  await expect(page.getByTestId('alert-headline')).toContainText('Campaign X');
  await expect(page.getByTestId('delivery-status')).toContainText(/Email/i);
});

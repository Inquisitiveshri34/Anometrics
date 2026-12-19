import { expect, test } from '../support/fixtures';

const MAILPIT = process.env['MAILPIT_BASE'] ?? 'http://localhost:8025';

test.use({ loginAs: 'meera' });

test('the "Mute this campaign" link in an alert email opens the mute dialog and mutes', async ({
  page,
  request,
}) => {
  const list = await (await request.get(`${MAILPIT}/api/v1/messages`)).json();
  const message = list.messages.find(
    (m: { Subject: string; To: { Address: string }[] }) =>
      m.Subject.startsWith('[Critical] Campaign X: spend') &&
      m.To[0].Address === 'meera@example.com',
  );
  expect(message, 'no critical spend email for Campaign X in Mailpit').toBeTruthy();
  const full = await (await request.get(`${MAILPIT}/api/v1/message/${message.ID}`)).json();
  const link = (full.Text as string).match(
    /Mute this campaign:\s+http:\/\/localhost:4200(\/campaigns\/[0-9a-f-]{36}\?mute=1)/,
  )?.[1];
  expect(link, 'no mute link in the email').toBeTruthy();

  await page.goto(link!);
  // A mute left over from an earlier run is ended first, so the test starts from "not muted".
  await expect(page.getByTestId('mute-flow')).toBeAttached();
  if (await page.getByTestId('mute-end').isVisible()) {
    await page.getByTestId('mute-end').click();
    await expect(page.getByTestId('mute-end')).toHaveCount(0);
    await page.goto(link!);
  }

  // Not muted: the dialog opens by itself, and mute=1 is gone from the address bar.
  await expect(page.getByTestId('mute-confirm')).toBeVisible();
  await expect(page).not.toHaveURL(/mute=1/);
  await page.getByTestId('mute-days').selectOption('3');
  await page.getByTestId('mute-confirm').click();
  await expect(page.getByTestId('muted-label')).toContainText('Muted until');
  await expect(page.getByTestId('mute-end')).toBeVisible();

  // Opening the link again for a muted campaign shows the mute, with Change / End mute.
  await page.goto(link!);
  await expect(page.getByTestId('muted-label')).toContainText('Muted until');
  await expect(page.getByTestId('mute-button')).toContainText('Change mute');
  await expect(page.getByTestId('mute-confirm')).toHaveCount(0);

  // Leave the demo data as it was.
  await page.getByTestId('mute-end').click();
  await expect(page.getByTestId('mute-end')).toHaveCount(0);
});

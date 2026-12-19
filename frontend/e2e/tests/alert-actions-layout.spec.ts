import { expect, test } from '../support/fixtures';

test('status and mute actions share one row on a wide screen, and a muted campaign shows on its page', async ({
  page,
}) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto('/alerts?severity=critical');
  await page.getByTestId('alert-row').first().getByTestId('alert-link').click();
  await page.getByTestId('mute-button').click();
  await page.getByTestId('mute-confirm').click();
  await expect(page.getByTestId('muted-label')).toContainText('Muted until');

  const tops = async (ids: string[]) =>
    Promise.all(ids.map(async (id) => (await page.getByTestId(id).first().boundingBox())?.y ?? -1));
  const ids = ['muted-label', 'mute-button', 'mute-end'];
  const open = await page.getByTestId('status-acknowledge').count();
  if (open > 0) ids.unshift('status-acknowledge');
  const ys = await tops(ids);
  const centres = await Promise.all(
    ids.map(async (id) => {
      const box = await page.getByTestId(id).first().boundingBox();
      return (box?.y ?? 0) + (box?.height ?? 0) / 2;
    }),
  );
  expect(Math.max(...centres) - Math.min(...centres)).toBeLessThan(12);
  expect(ys.every((y) => y > 0)).toBe(true);

  // The campaign page shows the same mute, read-only, under the campaign name.
  await page.locator('a[href^="/campaigns/"]').first().click();
  await expect(page.getByTestId('campaign-header').getByTestId('muted-label')).toContainText(
    'Muted until',
  );
  await expect(page.getByTestId('mute-end')).toHaveCount(0);
});

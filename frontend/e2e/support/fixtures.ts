import AxeBuilder from '@axe-core/playwright';
import { expect, test as base, type Page } from '@playwright/test';

export const DEMO_PASSWORD = process.env['DEMO_PASSWORD'] ?? 'demo-password-123';
export type DemoUser = 'sana' | 'meera' | 'arjun' | 'admin';

type Options = { loginAs: DemoUser | null };
type Fixtures = { checkA11y: (target?: Page) => Promise<void> };

export const test = base.extend<Fixtures & Options>({
  loginAs: ['sana', { option: true }],
  page: async ({ page, loginAs }, use) => {
    if (loginAs) {
      const response = await page.request.post('/api/v1/auth/login', {
        data: { email: `${loginAs}@example.com`, password: DEMO_PASSWORD },
      });
      expect(response.ok(), `login as ${loginAs} failed: ${response.status()}`).toBeTruthy();
    }
    await use(page);
  },
  checkA11y: async ({ page }, use) => {
    await use(async (target?: Page) => {
      const results = await new AxeBuilder({ page: target ?? page })
        .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
        .analyze();
      const serious = results.violations.filter(
        (v) => v.impact === 'serious' || v.impact === 'critical',
      );
      expect(
        serious,
        JSON.stringify(
          serious.map((v) => ({ id: v.id, nodes: v.nodes.map((n) => n.target) })),
          null,
          2,
        ),
      ).toEqual([]);
    });
  },
});

export { expect };

import AxeBuilder from '@axe-core/playwright';
import { expect, test as base, type Page } from '@playwright/test';

type Fixtures = { checkA11y: (target?: Page) => Promise<void> };

export const test = base.extend<Fixtures>({
  checkA11y: async ({ page }, use) => {
    await use(async (target?: Page) => {
      const results = await new AxeBuilder({ page: target ?? page })
        .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
        .analyze();
      const serious = results.violations.filter((v) => v.impact === 'serious' || v.impact === 'critical');
      expect(serious, JSON.stringify(serious.map((v) => ({ id: v.id, nodes: v.nodes.map((n) => n.target) })), null, 2)).toEqual([]);
    });
  },
});

export { expect };

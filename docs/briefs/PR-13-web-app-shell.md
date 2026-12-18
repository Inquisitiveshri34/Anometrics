# PR-13 — Angular shell, routing, generated API client and E2E setup

| Field | Value |
| --- | --- |
| Milestone | M4 MVP dashboard |
| Branch | `web/app-shell` |
| Backlog | AN-051 |
| Stories / requirements | US-02 (UI); NFR-10 |
| Depends on | PR-03, PR-12 |
| Size | M |

> **Change from `PR_plan.md`:** Playwright (E2E) is set up here instead of PR-16, so every UI PR has its own end-to-end tests.

## 1. Goal

A navigable, accessible application frame — header, navigation, account switcher, toasts, skip link — that talks to the API through a typed client generated from `openapi/openapi.json`; plus the Playwright + axe setup and seed used by all UI PRs.

## 2. Context

The API serves accounts, KPIs, campaigns, series and alerts. `make seed-demo` loads `synthetic_mini`. The root component shows a title only.

## 3. Files

**Add**

| File | Responsibility |
| --- | --- |
| `frontend/scripts/generate-api.mjs` | Runs `openapi-typescript ../openapi/openapi.json -o src/app/core/api/schema.d.ts` |
| `frontend/src/app/core/api/schema.d.ts` | Generated types (committed) |
| `frontend/src/app/core/api/api-client.ts` | Injectable typed wrapper over `HttpClient`: `getAccounts()`, `getAccount(id)`, `getKpis(id, range)`, `getCampaigns(id, range)`, `getCampaign(id)`, `getSeries(id, metric, range)`, `getAlerts(query)`, `getAlert(id)` |
| `frontend/src/app/core/account-context.ts` | Signals: `accounts`, `selectedAccountId`, `selectedAccount`; loads accounts once; selection read from / written to the `?account=` query parameter; default = first account by name |
| `frontend/src/app/core/error-interceptor.ts` | Problem-details error → toast with `detail` (fallback `title`, then "Something went wrong.") |
| `frontend/src/app/core/toast-service.ts` | Signal-based toast queue (auto-dismiss after 6 s) |
| `frontend/src/app/core/layout/app-shell.ts/.html/.css` | Header with `data-testid="app-title"` ("Anometrics"), account switcher, nav links, `<main id="main-content" data-testid="main-content" tabindex="-1">`, skip link `data-testid="skip-link"` as the first focusable element |
| `frontend/src/app/core/layout/account-switcher.ts/.html/.css` | Labelled `<select data-testid="account-switcher">` with accounts **sorted by name**; optional "All accounts" option (`value=""`) only when the current route sets `allowAll` |
| `frontend/src/app/shared/components/toast-host/toast-host.ts/.html/.css` | `aria-live="polite"` region; each toast `data-testid="toast"` |
| `frontend/src/app/shared/components/empty-state/empty-state.ts/.html` | Reusable empty block |
| `frontend/src/app/features/overview/overview-page.ts/.html` | Placeholder page "Overview" (filled in PR-14) |
| `frontend/src/app/features/alerts/alerts-placeholder.ts` | Placeholder "Alerts" (replaced in PR-16) |
| Unit specs | `api-client.spec.ts`, `account-context.spec.ts`, `error-interceptor.spec.ts`, `app-shell.spec.ts` (§5.3) |
| `frontend/e2e/playwright.config.ts` | **Exact, §5.1** |
| `frontend/e2e/global-setup.ts` | **Exact, §5.1** |
| `frontend/e2e/support/fixtures.ts` | **Exact, §5.1** |
| `frontend/e2e/tests/shell.spec.ts` | **Locked, §5.2** |
| `.github/workflows/e2e.yml` | On PRs to `main` and nightly: `docker compose up -d --build`, wait for health, `make migrate`, `npx playwright install --with-deps chromium`, `make e2e`, upload `playwright-report` |
| `scripts/verify/pr-13.sh` | **Exact, §6** |

**Navigation test IDs:** `nav-overview` (→ `/overview`), `nav-alerts` (→ `/alerts`). Later PRs add `nav-settings`, `nav-jobs`.

**Modify**

| File | Change |
| --- | --- |
| `frontend/src/app/app.routes.ts` | `''` → shell with children: `overview` (lazy), `alerts` (lazy, `data: { allowAll: true }`); `''` redirects to `overview` |
| `frontend/src/app/app.ts/.html` | Root renders `<router-outlet />` only (the shell owns `app-title`) |
| `frontend/src/app/app.spec.ts` | Update to render the shell route and still find `app-title` |
| `frontend/src/app/app.config.ts` | Register interceptors |
| `frontend/package.json` | Dev deps `openapi-typescript`, `@playwright/test`, `@axe-core/playwright`; scripts `generate:api`, `e2e` (`playwright test -c e2e/playwright.config.ts`) |
| `Makefile` | `api-client` also runs `cd frontend && npm run generate:api`; `seed-e2e` → `docker compose exec -T api anometrics demo seed --manifest ../data/manifests/synthetic_mini.yaml --fixture e2e`; `e2e` → `cd frontend && npm run e2e` |
| `.github/workflows/ci.yml` | `contract` job also regenerates `schema.d.ts` and fails on diff |
| `CHANGELOG.md` | Unreleased: "Angular shell, typed API client, Playwright setup" |

## 4. Implementation notes

- Standalone components, signals, `ChangeDetectionStrategy.OnPush`.
- No hard-coded API URLs: everything goes through `/api/v1` (proxied in dev).
- Account switcher label: "Account" (visible label, not only `aria-label`).

## 5. Tests

### 5.1 E2E infrastructure — create exactly

`frontend/e2e/playwright.config.ts`

```ts
import { defineConfig, devices } from '@playwright/test';

export default defineConfig({
  testDir: './tests',
  globalSetup: './global-setup.ts',
  timeout: 30_000,
  expect: { timeout: 10_000 },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [['list'], ['html', { open: 'never', outputFolder: '../playwright-report' }]],
  outputDir: '../test-results',
  use: {
    baseURL: process.env['WEB_BASE'] ?? 'http://localhost:4200',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
});
```

`frontend/e2e/global-setup.ts`

```ts
import { execSync } from 'node:child_process';
import { resolve } from 'node:path';

export default async function globalSetup(): Promise<void> {
  if (process.env['E2E_SKIP_SEED'] === '1') return;
  const repoRoot = resolve(__dirname, '..', '..');
  execSync('make seed-e2e', { cwd: repoRoot, stdio: 'inherit' });
}
```

`frontend/e2e/support/fixtures.ts` (PR-17 extends this file)

```ts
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
```

### 5.2 Locked E2E test — create exactly, never edit

`frontend/e2e/tests/shell.spec.ts`

```ts
import { expect, test } from '../support/fixtures';

test('shell shows the product, navigation and the demo accounts', async ({ page, checkA11y }) => {
  await page.goto('/');
  await expect(page).toHaveURL(/\/overview/);
  await expect(page.getByTestId('app-title')).toContainText('Anometrics');
  await expect(page.getByTestId('nav-overview')).toBeVisible();
  await expect(page.getByTestId('nav-alerts')).toBeVisible();
  await expect(page.getByTestId('account-switcher').locator('option')).toHaveText(['Client B Fitness', 'Décor Store']);
  await checkA11y();
});

test('choosing an account is kept in the URL', async ({ page }) => {
  await page.goto('/overview');
  await page.getByTestId('account-switcher').selectOption({ label: 'Décor Store' });
  await expect(page).toHaveURL(/account=[0-9a-f-]{36}/);
  await page.reload();
  await expect(page.getByTestId('account-switcher')).toHaveValue(/[0-9a-f-]{36}/);
  const selected = page.getByTestId('account-switcher').locator('option:checked');
  await expect(selected).toHaveText('Décor Store');
});

test('the first Tab focuses the skip link, which moves focus to the main content', async ({ page }) => {
  await page.goto('/overview');
  await page.keyboard.press('Tab');
  await expect(page.getByTestId('skip-link')).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(page.getByTestId('main-content')).toBeFocused();
});

test('API errors appear as readable toasts', async ({ page }) => {
  await page.route('**/api/v1/accounts**', (route) =>
    route.fulfill({
      status: 500,
      contentType: 'application/problem+json',
      body: JSON.stringify({ title: 'Server error', detail: 'Something went wrong on our side.', status: 500, code: 'INTERNAL_ERROR' }),
    }),
  );
  await page.goto('/overview');
  await expect(page.getByTestId('toast')).toContainText('Something went wrong on our side.');
});
```

### 5.3 Additional tests you must write (unit, Angular)

- `api-client.spec.ts`: each method calls the right URL with the right query parameters (`HttpTestingController`).
- `account-context.spec.ts`: default selection is the first account by name; URL sync both ways.
- `error-interceptor.spec.ts`: `detail` → `title` → generic fallback.
- `app-shell.spec.ts`: nav renders; skip link targets `#main-content`.

## 6. Verify script — create exactly

`scripts/verify/pr-13.sh`

```bash
#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-13 verification =="
need npm

step "stack up" make up
for _ in $(seq 1 120); do curl -fsS "$WEB_BASE" >/dev/null 2>&1 && curl -fsS "$API_BASE/health" >/dev/null 2>&1 && break; sleep 1; done
stack_up
step "migrate" make migrate
step "lint" make lint
step "all unit + integration tests" make test
step "API client regenerated without changes" make api-client
git diff --quiet -- openapi/ frontend/src/app/core/api/ && pass "generated client is committed and current" || fail "commit the regenerated client"
step "install Playwright browser" bash -c "cd frontend && npx playwright install chromium"
step "E2E: shell (seeds data first)" bash -c "cd frontend && npx playwright test -c e2e/playwright.config.ts tests/shell.spec.ts"
step "frontend production build within budget" bash -c "cd frontend && npm run build"

echo "All PR-13 checks passed."
```

## 7. Manual checks before merge

| # | Check | Expected |
| --- | --- | --- |
| 1 | `bash scripts/verify/pr-13.sh` | All PASS |
| 2 | Use the app with keyboard only | Every control reachable; focus visible |
| 3 | Stop the `api` container and reload the page | A toast, no blank screen or stack trace |

## 8. PR description (paste)

> **PR-13 — App shell.** Shell layout, navigation, accessible account switcher with URL sync, toasts from problem details, typed API client generated from OpenAPI, Playwright + axe setup, E2E workflow. Linked: AN-051; closes AC-02.1 (UI listing). Tested: `bash scripts/verify/pr-13.sh` all PASS. Locked test changes: none.

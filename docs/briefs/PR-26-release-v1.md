# PR-26 — Release hardening and v1.0.0

| Field | Value |
| --- | --- |
| Milestone | M8 Evaluation and release (exit) |
| Branch | `release/v1-hardening` |
| Backlog | AN-103 – AN-106, AN-108 |
| Requirements | NFR-03, NFR-06, NFR-08, NFR-10, NFR-14, NFR-16; PRD §9 release criteria |
| Depends on | All previous PRs |
| Size | L |

## 1. Goal

Prove the non-functional requirements (security headers and audits, accessibility, browser and phone compatibility, performance), finish the documentation, add a single release check script, and release **v1.0.0**.

## 2. Context

Everything is built. This PR adds tests and checks, small fixes they reveal, and documentation. Read PRD §9 and NFR-03/06/10/14/16.

## 3. Files

**Add**

| File | Responsibility |
| --- | --- |
| `backend/anometrics/api/security_headers.py` | Middleware adding `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin`, `Cache-Control: no-store` on API responses (and `Strict-Transport-Security` when `ANOMETRICS_ENV=cloud`) |
| `backend/tests/acceptance/test_pr26_security.py` | **Locked, §5.1** |
| `frontend/e2e/tests/accessibility.spec.ts` | **Locked, §5.2** |
| `frontend/e2e/tests/mobile.spec.ts` | **Locked, §5.2** |
| `frontend/lighthouserc.json` | Lighthouse CI: overview and alerts pages; assertions performance ≥ 0.8, accessibility ≥ 0.95; initial JS ≤ 500 kB |
| `perf/locustfile.py`, `perf/README.md` | Load test of `/accounts/{id}/kpis`, `/campaigns/{id}/series`, `/alerts` as a logged-in user; how to read p95 |
| `scripts/verify/all.sh` | **Exact, §6.2** |
| `scripts/build_traceability.py` | Builds `docs/requirements/traceability-matrix.md` from locked-test files (PR number → AC IDs listed in each brief's "PR description") |
| `docs/deployment/local-setup.md` | Fresh clone → dashboard in 3 commands |
| `docs/operations/troubleshooting.md` | Common errors and fixes |
| `docs/user-guide/user-guide.md`, `docs/user-guide/faq.md` | For business users |
| `docs/portfolio/resume-entries.md`, `demo-script.md`, `interview-defence.md` | Using **measured** numbers only (from the evaluation report and NFR results) |
| `docs/testing/release-test-report.md` | NFR results table, E2E matrix (3 engines + mobile), evaluation summary, open defects (no S1/S2) |
| `docs/requirements/traceability-matrix.md` | Generated |
| `scripts/verify/pr-26.sh` | **Exact, §6.1** |

**Modify**

| File | Change |
| --- | --- |
| `backend/anometrics/main.py` | Register the security-headers middleware; CORS only for `APP_BASE_URL` |
| `frontend/e2e/playwright.config.ts` | Remove `globalSetup`; projects chained so **each browser starts from freshly seeded data**: `seed-1` (`testMatch: /seed\.setup\.ts/`) → `chromium` (deps `seed-1`) → `seed-2` (deps `chromium`) → `firefox` (deps `seed-2`) → `seed-3` (deps `firefox`) → `webkit` (deps `seed-3`); browser projects use Desktop Chrome / Firefox / Safari devices. Running a single project with `--project=chromium` still runs `seed-1` first |
| `frontend/e2e/tests/seed.setup.ts` (new) | `import { test as setup } from '@playwright/test'` + one setup test (with `setup.setTimeout(300_000)`, since seeding takes a minute or more) that clears Mailpit (best effort) and runs `make seed-e2e` from the repo root (skipped when `E2E_SKIP_SEED=1`) |
| `.github/workflows/e2e.yml` | Install all three browsers; run all projects; Lighthouse CI step |
| `.github/workflows/ci.yml` | `pip-audit` and `npm audit --audit-level=high` jobs |
| `README.md` | Final: pitch, live demo link, screenshots (synthetic data), how it works, evaluation headline (measured), quick start, docs index, skills, roadmap, licence, author |
| `CHANGELOG.md` | `## [1.0.0]` section |
| `docs/requirements/PRD.md` | §9 release criteria ticked with evidence links |
| `docs/planning/risk-register.md` | Final statuses |

## 4. Implementation notes

Fix what the new tests reveal (contrast, focus order, small-screen layout) in the smallest possible changes; list each fix in the PR description.

## 5. Tests

### 5.1 Locked backend tests — create exactly, never edit

`backend/tests/acceptance/test_pr26_security.py`

```python
"""PR-26 acceptance tests: API security headers, CORS, no secrets or full recipient emails in responses."""
from __future__ import annotations

import json

import pytest

from tests.helpers.mini import quick_seed

pytestmark = pytest.mark.integration


def test_api_security_headers(api):
    response = api.get("/health", auth=False)
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "same-origin"
    assert "no-store" in response.headers["cache-control"]


def test_cors_allows_only_the_app_origin(api):
    allowed = api.client.options("/api/v1/accounts", headers={
        "Origin": "http://localhost:4200", "Access-Control-Request-Method": "GET"})
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:4200"
    denied = api.client.options("/api/v1/accounts", headers={
        "Origin": "http://evil.example", "Access-Control-Request-Method": "GET"})
    assert denied.headers.get("access-control-allow-origin") != "http://evil.example"


def test_responses_never_contain_hashes_or_tokens(tmp_path, cli, api, sql):
    quick_seed(cli, tmp_path)
    alert = str(sql("SELECT id FROM alerts LIMIT 1")[0]["id"])
    account = str(sql("SELECT id FROM accounts LIMIT 1")[0]["id"])
    bodies = [api.get(path).text for path in (
        "/me", "/accounts", f"/accounts/{account}/settings", f"/alerts/{alert}", "/alerts", "/job-runs")]
    for body in bodies:
        lowered = body.lower()
        assert "password_hash" not in lowered and "token_hash" not in lowered
        assert "$argon2" not in lowered


def test_email_recipients_are_masked(tmp_path, cli, api, sql):
    quick_seed(cli, tmp_path)
    alert = sql("SELECT id, severity FROM alerts LIMIT 1")[0]
    sql("INSERT INTO notifications (alert_id, channel, recipient, alert_severity, status, attempts) "
        "VALUES (:a, 'email', 'meera@example.com', :s, 'sent', 1)", a=alert["id"], s=alert["severity"])
    body = api.get(f"/alerts/{alert['id']}").json()
    recipients = [n["recipient"] for n in body["notifications"] if n["channel"] == "email"]
    assert recipients == ["m***@example.com"]
    assert "meera@example.com" not in json.dumps(body)
```

### 5.2 Locked E2E tests — create exactly, never edit

`frontend/e2e/tests/accessibility.spec.ts`

```ts
import type { Page } from '@playwright/test';
import { expect, test } from '../support/fixtures';

async function tabTo(page: Page, testId: string, max = 80) {
  for (let i = 0; i < max; i++) {
    await page.keyboard.press('Tab');
    const focused = await page.evaluate(() => document.activeElement?.getAttribute('data-testid'));
    if (focused === testId) return;
  }
  throw new Error(`could not reach ${testId} with the keyboard`);
}

test('E2E-12: an alert can be acknowledged with the keyboard only', async ({ page }) => {
  await page.goto('/alerts?severity=critical&status=open');
  await expect(page.getByTestId('alert-row').first()).toBeVisible();
  await tabTo(page, 'alert-link');
  await page.keyboard.press('Enter');
  await expect(page).toHaveURL(/\/alerts\/[0-9a-f-]{36}/);
  await tabTo(page, 'status-acknowledge');
  await page.keyboard.press('Enter');
  await expect(page.getByTestId('status-note')).toBeFocused();
  await page.keyboard.type('Checked with the keyboard');
  await tabTo(page, 'status-confirm');
  await page.keyboard.press('Enter');
  await expect(page.getByTestId('alert-status')).toContainText('Acknowledged');
});

test('E2E-13: the chart table toggle works with the keyboard', async ({ page, checkA11y }) => {
  await page.goto('/overview');
  await page.getByTestId('account-switcher').selectOption({ label: 'Décor Store' });
  await page.getByTestId('campaign-row').filter({ hasText: 'Campaign X' }).getByTestId('campaign-link').click();
  await page.getByTestId('chart-table-toggle').focus();
  await page.keyboard.press('Space');
  await expect(page.getByTestId('chart-table')).toBeVisible();
  await checkA11y();
});

test('core pages have no serious accessibility violations', async ({ page, checkA11y }) => {
  for (const path of ['/overview', '/alerts', '/settings', '/jobs']) {
    await page.goto(path);
    await page.waitForLoadState('networkidle');
    await checkA11y();
  }
  await page.goto('/alerts?severity=critical');
  await page.getByTestId('alert-row').first().getByTestId('alert-link').click();
  await expect(page.getByTestId('alert-headline')).toBeVisible();
  await checkA11y();
});

test.describe('signed out', () => {
  test.use({ loginAs: null });
  test('the login page is accessible', async ({ page, checkA11y }) => {
    await page.goto('/login');
    await checkA11y();
  });
});
```

`frontend/e2e/tests/mobile.spec.ts`

```ts
import { expect, test } from '../support/fixtures';

test.use({ viewport: { width: 360, height: 740 } });

test('E2E-14: on a 360 px phone the alert detail is readable and actionable', async ({ page }) => {
  await page.goto('/alerts?severity=critical');
  await page.getByTestId('alert-row').first().getByTestId('alert-link').click();
  await expect(page.getByTestId('alert-headline')).toBeVisible();
  await expect(page.getByTestId('alert-what-to-check')).toBeVisible();
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflow).toBeLessThanOrEqual(1);
  const action = page.getByTestId('mute-button');
  await action.scrollIntoViewIfNeeded();
  await expect(action).toBeInViewport();
});

test('the overview fits a phone screen', async ({ page }) => {
  await page.goto('/overview');
  await expect(page.getByTestId('kpi-card-cost')).toBeVisible();
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflow).toBeLessThanOrEqual(1);
});
```

### 5.3 Additional checks you must add

- Lighthouse CI configuration passing locally against the production build served by the web image.
- `perf/locustfile.py` runnable with `locust -f perf/locustfile.py --headless -u 10 -r 2 -t 2m --host <api>`.

## 6. Scripts — create exactly

### 6.1 `scripts/verify/pr-26.sh`

```bash
#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-26 verification =="
bash "$(dirname "$0")/all.sh"
for f in docs/deployment/local-setup.md docs/operations/troubleshooting.md docs/user-guide/user-guide.md \
         docs/testing/release-test-report.md docs/requirements/traceability-matrix.md docs/portfolio/resume-entries.md; do
  [ -s "$f" ] && pass "doc present: $f" || fail "doc missing: $f"
done
grep -q "\[1.0.0\]" CHANGELOG.md && pass "CHANGELOG has 1.0.0" || fail "add the 1.0.0 section"
echo "All PR-26 checks passed. After merging: git tag v1.0.0 && git push --tags"
```

### 6.2 `scripts/verify/all.sh` (release check)

```bash
#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== Anometrics release check =="
need docker
need npm
need uv

step "stack up" make up
for _ in $(seq 1 120); do curl -fsS "$WEB_BASE" >/dev/null 2>&1 && curl -fsS "$API_BASE/health" >/dev/null 2>&1 && break; sleep 1; done
stack_up
step "migrate" make migrate
step "lint" make lint
step "unit + integration + acceptance tests with coverage gates" make test

acceptance="$(ls backend/tests/acceptance/test_pr*.py | wc -l | tr -d ' ')"
[ "$acceptance" -ge 21 ] && pass "all backend acceptance files present ($acceptance)" || fail "expected >= 21 acceptance files, found $acceptance"
specs="$(ls frontend/e2e/tests/*.spec.ts | wc -l | tr -d ' ')"
[ "$specs" -ge 11 ] && pass "all E2E specs present ($specs)" || fail "expected >= 11 E2E specs, found $specs"

step "API contract up to date" make api-client
git diff --quiet -- openapi/ frontend/src/app/core/api/ && pass "contract committed" || fail "commit regenerated contract"
step "install browsers" bash -c "cd frontend && npx playwright install chromium firefox webkit"
step "E2E on Chromium, Firefox and WebKit" make e2e
step "production images build" bash -c "docker build --target runtime -t anometrics-api:release backend && docker build --target runtime -t anometrics-web:release -f frontend/Dockerfile ."
step "Python dependency audit" bash -c "cd backend && uv run pip-audit"
step "npm audit (high and above)" bash -c "cd frontend && npm audit --audit-level=high"
! git ls-files | grep -E '(^|/)\.env$' && pass ".env is not committed" || fail ".env is committed"
! git ls-files data/raw | grep -v ".gitkeep" && pass "no raw data committed" || fail "raw data committed"

echo "Release check passed."
```

## 7. Manual checks before merge

| # | Check | Expected |
| --- | --- | --- |
| 1 | `bash scripts/verify/pr-26.sh` | All PASS |
| 2 | `locust … --host https://<api-url>` against a warm deployment | p95 ≤ 800 ms for the three endpoints (record numbers in the release test report) |
| 3 | Lighthouse CI | Thresholds met |
| 4 | Fresh clone on another machine following `local-setup.md` | Dashboard with alerts in ≤ 3 commands |
| 5 | Screen-reader spot check on alert detail | Severity announced as text; actions reachable |
| 6 | Every PRD §9 release criterion ticked with an evidence link | Done |
| 7 | After merge: `git tag v1.0.0 && git push --tags`; GitHub Release with notes and the demo video | Released |

## 8. PR description (paste)

> **PR-26 — v1.0.0 hardening.** API security headers, CORS restriction, secret/recipient exposure tests, keyboard/axe/mobile E2E on three engines, Lighthouse and load-test setup, dependency audits, release check script, final docs and traceability matrix. Fixes found: <list>. Linked: AN-103–AN-106, AN-108; NFR-03, NFR-06, NFR-08, NFR-10, NFR-14, NFR-16. Tested: `bash scripts/verify/pr-26.sh` all PASS. Locked test changes: none.

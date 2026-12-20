# Release test report: v1.0.0 candidate

Run on a developer machine (macOS, Apple silicon, Docker Compose stack, dev web server) on 2026-12-21, branch `release/v1-hardening`. Numbers marked **to record** need a run that cannot be done from a developer machine; they are listed in the PR's manual checks.

## 1. Result at a glance

| Area | Result | Status |
| --- | --- | --- |
| Backend unit tests | 418 passed | Pass |
| Backend integration + acceptance tests | 259 passed (21 acceptance files) | Pass |
| Frontend unit tests | 246 passed (28 files); statements 92.6%, lines 94.5% | Pass |
| `make lint` | ruff, mypy, import-linter, ESLint, Prettier clean | Pass |
| E2E, Chromium | 57 passed, 0 failed | Pass |
| E2E, Firefox | 57 passed, 0 failed | Pass |
| E2E, WebKit (macOS host) | 55 passed, **2 failed** (see §3) | **Open** |
| Lighthouse CI (production web image) | see §2 | Pass |
| Load test (local) | p95 ≤ 24 ms for the three endpoints | Pass (local only) |
| Load test (Cloud Run) | to record | Open |
| `pip-audit` | no known vulnerabilities | Pass |
| `npm audit --audit-level=high` | 0 high or critical (7 moderate, all in dev tooling) | Pass |

## 2. Non-functional requirements

| NFR | Target | Evidence | Status |
| --- | --- | --- | --- |
| NFR-03 Security | No secrets in repo/logs; authenticated routes; OWASP-aligned | `test_pr26_security.py` (headers, CORS, no hashes or tokens, masked recipients); audits above; `.env` and raw data not committed (checked by `all.sh`) | Pass |
| NFR-06 Performance | API p95 ≤ 800 ms; page interactive ≤ 3 s | Locust, 10 users, 40 s, local stack, 328 requests, 0 failures: `kpis` p95 18 ms, `series` p95 24 ms, `alerts` p95 17 ms. Lighthouse, production image: `/overview` performance 0.93, `/alerts` 0.91; time to interactive about 1.3 to 1.4 s on the first run | Pass locally; deployed run to record |
| NFR-08 Portability | One-command local start; same images locally and in cloud | `make up`, production images build in `all.sh` | Pass |
| NFR-10 Accessibility | WCAG 2.2 AA for core pages | axe (WCAG 2.0/2.1 A and AA tags, serious and critical) clean on Overview, Alerts, Settings, Jobs, alert detail, campaign page with chart table, login; keyboard-only E2E for acknowledging an alert and for the chart table; Lighthouse accessibility 0.98 (`/overview`) and 1.0 (`/alerts`) | Pass on Chromium and Firefox; keyboard alert test open on WebKit/macOS (§3). Screen-reader spot check is manual |
| NFR-14 Compatibility | Latest Chrome, Edge, Firefox, Safari; 360 px+ | E2E on Chromium and Firefox (all pass) and WebKit (2 failures, §3); 360 px specs pass on all three; no horizontal page overflow on alert detail or overview | Partly open |
| NFR-16 Privacy | Only aggregated campaign metrics | No end-user fields in the schema; responses checked for hashes and tokens | Pass |

Lighthouse thresholds: performance ≥ 0.8, accessibility ≥ 0.95, scripts ≤ 500 kB. One run per page (single-run scores vary by a few points). The first run found a layout shift of 0.754 on `/alerts` (performance 0.76, below the threshold); fixed by fixed column widths and a reserved table height (now 0.197 and 0.91).

## 3. E2E matrix

| Spec group | Chromium | Firefox | WebKit |
| --- | --- | --- | --- |
| Shell, auth, overview, campaign, alerts, workflow, settings, status, email, toasts | Pass | Pass | Pass, except the skip link |
| Skip link (`shell.spec.ts`) | Pass | Pass | **Fail on macOS** |
| Keyboard acknowledge (`accessibility.spec.ts`, E2E-12) | Pass | Pass | **Fail on macOS** |
| Chart table toggle, axe, login accessibility | Pass | Pass | Pass |
| 360 px phone (`mobile.spec.ts`, E2E-14) | Pass | Pass | Pass |

The two WebKit failures have one cause and are not an application fault: on macOS, WebKit's **Tab key does not move focus to links or buttons** (only text fields); Option+Tab does. Measured with a three-element page (link, button, input) in Playwright WebKit on macOS: `Tab` gave `input, BODY, input`; `Alt+Tab` gave `link, button, input`. The locked tests press plain Tab and wait for a link (`alert-link`, `skip-link`). On Linux WebKit, which CI uses, Tab reaches links. **Decision needed from the owner** (locked tests cannot be changed by the implementer): run WebKit only on Linux/CI, or change the two tests to use `Alt+Tab` on macOS WebKit.

## 4. Evaluation summary

From [the evaluation report](../evaluation/evaluation-report.md), default settings (z-score, 14 days, threshold 3.5):

| Dataset | Precision | Major recall | Median delay | False alarms / campaign-month |
| --- | --- | --- | --- | --- |
| `synthetic_v1` | 36.4% | 86% | 1 day | 0.77 |
| `synthetic_seasonal_v1` | 44.4% | 100% | 1 day | 0.30 |
| `synthetic_small_v1` | 20.0% | 67% | 1 day | 0.71 |
| `synthetic_shift_v1` | 35.7% | 100% | 1 day | 1.07 |

The 70% precision target is not met; the report explains the trade-offs.

## 5. Defects found in this PR

| ID | Defect | Severity | Fix |
| --- | --- | --- | --- |
| P26-1 | API responses lacked `nosniff`, referrer policy and `no-store` | S3 | `SecurityHeadersMiddleware` |
| P26-2 | Status dialog: keyboard focus did not move to the note field | S3 (accessibility) | Focus through an `effect` once the field exists |
| P26-3 | Alert list shifted while loading (CLS 0.754) | S3 | Fixed column widths, reserved height |

## 6. Open defects

No S1 or S2 defects are known. Open items: the two WebKit/macOS test-environment failures (§3), the deployed load test and the screen-reader check (manual).

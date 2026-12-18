# Anometrics — Test Strategy

> How Anometrics will be tested: goals, the test levels and what each one covers, tools, environments, test data and fixtures, CI quality gates and coverage targets, non-functional testing (security, performance, accessibility, compatibility), the separate evaluation of detection quality, entry and exit criteria per milestone, defect handling, traceability and reporting.

| Field | Value |
| --- | --- |
| Document | `docs/testing/test-strategy.md` |
| Version | 0.1 (draft) |
| Author | Diya Shrivastava |
| Last updated | 2026-12-17 |
| Related | [acceptance-criteria](../requirements/acceptance-criteria.md) · [non-functional-requirements](../requirements/non-functional-requirements.md) · [detection-method](../detection/detection-method.md) · [development-plan](../planning/development-plan.md) |
| Follow-on documents | `testing/test-plan.md` (per milestone), `testing/test-cases.md` (numbered cases), `testing/test-data.md` |

---

## 1. Goals

| # | Goal | Why it matters for Anometrics |
| --- | --- | --- |
| G1 | **Detection is mathematically correct** | Wrong maths = wrong alerts; the core value |
| G2 | **Jobs are idempotent and failure-safe** | The pipeline runs unattended every morning |
| G3 | **No data crosses account boundaries** | A single leak is a serious failure |
| G4 | **Alerts say exactly the right thing** | Explainability is a stated requirement (NFR-05) |
| G5 | **The user journeys work end to end** | The PRD journeys J1–J4 are the product |
| G6 | **Detection quality is measured, not assumed** | Precision/recall come from evaluation, reported honestly |

## 2. Principles

1. **Test at the lowest level that can catch the bug.** Maths in unit tests, SQL in integration tests, journeys in E2E.
2. **Pure core, thin shell.** Detection and templates have no I/O, so they get fast, exhaustive tests.
3. **Real database for anything touching SQL.** No SQLite stand-in; integration tests use PostgreSQL in Docker/CI.
4. **No real external calls in CI.** Google Ads and email are faked; real calls are manual smoke checks.
5. **Deterministic tests.** Fixed seeds, frozen clocks, injected sleepers; no flaky retries in tests.
6. **Tests are documentation.** Test names read as behaviour: `test_zero_conversion_requires_normal_clicks`.

## 3. Test levels

```mermaid
flowchart TB
    e2e["End-to-end (Playwright)<br/>~15 journeys · 3 browsers · axe"]
    contract["API & contract<br/>OpenAPI checks · generated client"]
    integ["Integration (pytest + PostgreSQL)<br/>jobs · repositories · API routes · fakes"]
    unit["Unit + property-based (pytest, hypothesis; Angular unit)<br/>detect · templates · formatting · validators · components"]
    eval["Detection evaluation (separate)<br/>labelled datasets · precision · recall · delay"]
    e2e --> contract --> integ --> unit
    eval -.-> unit

    classDef ui fill:#DCEBFA,stroke:#2F75B5,color:#1F4E79
    classDef data fill:#DFF2E1,stroke:#3C9A4B,color:#1E5B28
    classDef job fill:#FFF4CC,stroke:#C9A100,color:#6B5600
    class e2e,contract ui
    class integ data
    class unit,eval job
```

| Level | Scope | Tools | Runs | Typical count |
| --- | --- | --- | --- | --- |
| **Unit (backend)** | `detect`, `alerts.templates`, `core` (money, time), manifest validator, error classification, backoff schedule | pytest, `hypothesis`, freezegun-style clock injection | Every push | 250–400 |
| **Property-based** | Invariants of detection (§5.2) | `hypothesis` | Every push (bounded examples), nightly (more examples) | 10–20 properties |
| **Unit (frontend)** | Components, services, pipes (formatting), interceptors | Angular's unit test runner (Vitest is the default for new projects in recent Angular versions) | Every push | 80–150 |
| **Integration** | Ingest/detect/notify jobs against real PostgreSQL; repositories; every API route; auth flows; fake Google Ads service; fake SMTP | pytest, Docker PostgreSQL service, httpx ASGI client, mailpit or in-memory SMTP | Every push | 120–200 |
| **Contract** | OpenAPI document stable and valid; generated TypeScript client up to date; response models match | openapi-spec-validator, diff check in CI | Every push | — |
| **End-to-end** | PRD journeys through the real UI and API with seeded data | Playwright (Chromium, Firefox, WebKit), axe-core | On PRs to `main` and nightly | ~15 scenarios |
| **Detection evaluation** | Quality of detection on labelled datasets | `anometrics evaluate` | Manually at M2/M8 and when detection changes | Grid runs |
| **Manual / exploratory** | Real Google Ads test account smoke; email rendering in real clients; phone layout | Checklists | Before releases | — |

## 4. What each level must cover

### 4.1 Unit — detection (target ≥ 90% line coverage, all branches of rules)

| Area | Cases |
| --- | --- |
| Baseline selection | Exactly W clean days; fewer than W but ≥ min history; < min history → skip; flagged days skipped up to cap; paused days excluded; days before first activity excluded; undefined ratios excluded; window limited to 2W lookback |
| Scoring | z-score and MAD formulas on hand-computed series (including the worked examples in the detection doc); floor binding vs not binding; ratio null when baseline 0; direction |
| Volume rules | Each metric just below / at / above its threshold |
| Severity | Every row of the direction table; critical by z ≥ 6; critical by ratio ≥ 3 / ≤ 0.2; info for good directions |
| Zero-conversion | Fires (AC-11.1); clicks also zero → no (AC-11.2); low baseline → no (AC-11.3); late conversions arrive → retraction |
| Retractions | Revised value below threshold → retract; still above → update |

### 4.2 Unit — templates and formatting
- Golden-file tests for every template × direction × severity (alert spec §10).
- INR grouping, decimals, percentages, multiples vs percentages switch at 1.5×, date formats, truncation, HTML escaping.

### 4.3 Integration — jobs
| Scenario | Asserts |
| --- | --- |
| Ingest same input 3× | Identical tables; `revision` unchanged; one set of `job_runs` per run (NFR-02) |
| Changed value on re-fetch | `revision` +1; date returned as dirty |
| Successful fetch with a missing date | Filled zero row; `is_filled = true` |
| Failed fetch | No filled rows; account `failed`; other accounts processed |
| Concurrent ingest | Second run `skipped_locked` |
| Crash mid-run (exception injected after account 2) | Accounts 1–2 committed; 3 not; re-run completes cleanly |
| Detect on replayed `synthetic_v1` slice | Expected anomalies and grouped alerts exist; no duplicates on re-run |
| Notify twice | No duplicate notifications (unique key) |
| Email failure ×3 | Notification `failed`; in-app exists |
| Time zones | Accounts in `Asia/Kolkata`, `America/Los_Angeles`, `Pacific/Auckland`, `Europe/London` (DST change week) get the correct "yesterday" |

### 4.4 Integration — API
- Every route: happy path, validation error (422 with field path), not found, auth required (401).
- **Cross-account suite**: generated from the router list; for every route with an account/campaign/alert/settings ID, user A requests user B's resource → 404 (NFR-04). A test fails if a new route lacks the `Scope` dependency.
- Auth: login success/failure messages identical; lockout after 5 failures; refresh rotation; reuse of an old refresh token revokes the family; logout revokes.
- Alert status transitions: all allowed and disallowed pairs (409).

### 4.5 End-to-end journeys (Playwright)

| ID | Journey | Source |
| --- | --- | --- |
| E2E-01 | Log in → overview shows KPI cards for the default account | US-01, US-20 |
| E2E-02 | Planted spike visible on campaign chart; marker opens alert detail | J1, US-21, US-23 |
| E2E-03 | Alert list: filter critical + open, sort by severity, URL keeps filters | J2, US-22 |
| E2E-04 | Acknowledge with note → status and event shown | US-17 |
| E2E-05 | Mute campaign for 3 days → label shown | US-18 |
| E2E-06 | Change settings to MAD/28/3.5 → saved; invalid threshold rejected | J3, US-13 |
| E2E-07 | Stale-data banner appears after a failed run fixture | J4, US-25 |
| E2E-08 | Unread badge decreases when a notification is opened | US-19 |
| E2E-09 | Session expiry → silent refresh → request succeeds | US-03 |
| E2E-10 | Logout → protected page redirects to login | US-03 |
| E2E-11 | User B cannot open user A's alert URL (sees not found) | NFR-04 |
| E2E-12 | Keyboard-only: navigate alert list, open detail, change status | NFR-10 |
| E2E-13 | Chart "show as table" toggle | AC-21.3 |
| E2E-14 | Phone viewport (360 px): alert detail readable, actions reachable | NFR-14 |
| E2E-15 | Email captured in mailpit has correct subject and link that opens the alert | US-15 |

Each E2E test runs `axe` on the page it visits and fails on serious or critical violations.

## 5. Special techniques

### 5.1 Fakes and seams
| Dependency | Test double | Seam |
| --- | --- | --- |
| Google Ads API | `FakeGoogleAdsService` with scripted batches and errors | Adapter constructor takes the service |
| Time | Injected `Clock` returning fixed `now()` | All "today/yesterday" logic uses the clock |
| Sleep (backoff) | Injected `sleeper` that records delays | Backoff policy |
| Email | In-memory mailer in unit/integration; mailpit in E2E | Mailer interface |
| Randomness | Fixed seeds | Generator, jitter (seeded in tests) |

### 5.2 Property-based tests (hypothesis)
| Property | Statement |
| --- | --- |
| P1 No look-ahead | Changing any value after the target date never changes the target's score |
| P2 Scale invariance | Multiplying a metric's series by a positive constant doesn't change flags (when no absolute floor binds) |
| P3 Shift invariance | Adding a constant to a metric's series doesn't change its z-score (when the floor doesn't bind) |
| P4 Flat series | A constant series with noise below the floor never produces anomalies |
| P5 Monotonicity | Moving the target value further from the baseline never lowers \|z\| |
| P6 Idempotence | Scoring the same input twice gives identical results |
| P7 Exclusion cap | Never more than 3 flagged days are excluded from a window |

### 5.3 Golden files
Rendered alerts and selected API responses are stored as golden files; changes show up as reviewable diffs in PRs. Updating goldens requires an explicit flag (`--update-golden`), never automatic.

## 6. Test data and fixtures

| Fixture | Contents | Used by |
| --- | --- | --- |
| `acct_A` / `acct_B` / users `meera`, `arjun`, `sana`, `admin` | Accounts, links, settings (see acceptance-criteria §2) | Integration, E2E |
| `camp_X` series | 30 days with mean ₹3,880, σ ₹420 and a target spike day | Unit, integration |
| `camp_small` | Low-volume series | Unit |
| `tz_accounts` | Four accounts in different time zones | Integration |
| `synthetic_mini` | 2 accounts × 3 campaigns × 45 days with 4 planted anomalies; generated from a manifest in the repo | Integration, E2E seed |
| Google Ads fixtures | Customer, campaign and metric batches; error objects | Integration |
| `failed_run` | `job_runs` rows for banner tests | E2E |

Rules: fixtures are created through factories (`make_campaign(...)`), not hand-written SQL dumps; every fixture is synthetic; seeds are fixed; E2E seeds the database through the CLI (`anometrics demo seed --fixture e2e`).

## 7. Environments

| Environment | Purpose | Data | External services |
| --- | --- | --- | --- |
| Local | Development | Fixtures, `synthetic_v1` | Fakes, mailpit |
| CI | Automated gates | Fixtures; fresh PostgreSQL service per job | Fakes only |
| Cloud demo | Release checks, demo | `demo_live` rolling synthetic data + test Google Ads account | Real email provider, real Google Ads (test account) |

## 8. CI pipeline and quality gates

| Stage | Jobs | Gate (PR fails if…) |
| --- | --- | --- |
| 1 Static | ruff (lint + format check), mypy strict, import-linter, ESLint, Prettier check, TypeScript strict build | any error |
| 2 Unit | pytest unit + property (bounded), frontend unit | any failure; coverage below targets |
| 3 Integration | pytest integration with PostgreSQL service | any failure |
| 4 Contract | OpenAPI validation; generated client diff | spec invalid or client out of date |
| 5 Security | pip-audit, npm audit (high+), secret scanning (GitHub), Dockerfile lint | high/critical finding without an accepted exception |
| 6 Build | Backend and frontend images build | build failure |
| 7 E2E (PRs to `main`, nightly) | Compose stack + Playwright on 3 engines + axe | any failure or serious a11y violation |

### Coverage targets (enforced)

| Area | Target |
| --- | --- |
| `anometrics/detect` | ≥ 90% lines, 100% of rule branches listed in §4.1 |
| `anometrics/alerts/templates` | ≥ 90% |
| Backend overall | ≥ 75% |
| Frontend services and pipes | ≥ 70% |

Coverage is a floor, not a goal: a new rule without a test that names it fails review even if the percentage holds.

## 9. Non-functional testing

| Quality | Method | Target (from NFRs) | When |
| --- | --- | --- | --- |
| Performance | Load test of KPI, series and alert-list endpoints on 50 campaigns × 365 days (locust or k6), warm instances | p95 ≤ 800 ms | M8, before release |
| Frontend performance | Lighthouse on overview and alert pages | Interactive ≤ 3 s; initial JS ≤ 500 kB compressed | M8 |
| Job duration | `job_runs` durations on demo data | Pipeline ≤ 15 min; detect ≤ 60 s | M7, M8 |
| Security | Dependency audits; header tests; auth tests; manual review against the threat model; optional OWASP ZAP baseline scan of the demo URL | No high/critical open | M5, M8 |
| Accessibility | axe in E2E; manual keyboard walkthrough; screen-reader spot check of alert detail | WCAG 2.2 AA for core pages | M4, M8 |
| Compatibility | Playwright on Chromium, Firefox, WebKit; phone viewport | All E2E pass | M8 |
| Reliability | Crash-mid-run and triple-run integration tests; 3 consecutive scheduled cloud runs | 0 duplicates; 3/3 succeed | M1, M7 |

## 10. Detection evaluation (separate from pass/fail tests)

Evaluation answers "how good is the detector?", not "does the code work?". It is run with `anometrics evaluate` on labelled datasets and produces numbers that inform decisions, not CI failures.

| Item | Detail |
| --- | --- |
| Datasets | `synthetic_v1`, `synthetic_seasonal_v1`, `synthetic_small_v1`, `synthetic_shift_v1`, public set if OD5 succeeds |
| Metrics | Precision, recall (all labels and major labels), F1, median detection delay, false alarms per campaign-month, severity agreement |
| Grid | method × window × threshold × zero-conversion baseline (detection-method §11.2) |
| Outputs | `docs/evaluation/experiment-log.md`, results CSV, final `evaluation-report.md` |
| Regression guard | A small fixed replay (`synthetic_mini`) **is** a CI test: its 4 planted anomalies must all be detected at default settings |
| Honesty rule | Report what was measured, on which dataset (ID + checksum), with which commit; state limitations (R14) |

## 11. Entry and exit criteria

| Milestone | Entry | Exit (testing) |
| --- | --- | --- |
| M1 | Schema reviewed | Ingest integration suite green incl. idempotency, gap-fill and time-zone tests |
| M2 | M1 exit | Detection unit + property suites green; `synthetic_mini` replay detects 4/4 |
| M3 | M2 exit | Every route has integration tests; OpenAPI valid |
| M4 (MVP) | M3 exit | E2E-02 and E2E-03 green locally; axe clean on MVP pages |
| M5 | M4 exit | Auth + cross-account suites green; template goldens approved; E2E-01, 04, 06, 09, 10, 11, 15 green |
| M6 | M5 exit | Google Ads fakes suite green; manual smoke on test account recorded |
| M7 | M6 exit | 3 consecutive successful scheduled cloud runs; deploy workflow tested |
| M8 (v1) | M7 exit | All E2E on 3 engines green; NFR checks in §9 done; evaluation report written; no open high/critical defects |

## 12. Defect management

| Severity | Definition | Example | Rule |
| --- | --- | --- | --- |
| **S1 Critical** | Data leak, secret exposure, wrong alerts at scale, data loss | Cross-account read; duplicate alerts every run | Fix before any other work; add a regression test |
| **S2 High** | A core journey broken or a rule wrong | Zero-conversion rule never fires | Fix within the milestone |
| **S3 Medium** | Feature works with a workaround | Filter not kept in URL | Schedule in backlog |
| **S4 Low** | Cosmetic | Misaligned label | Backlog |

Each defect is a GitHub issue labelled `bug` + severity, linked to the failing test or acceptance criterion. Every fixed S1/S2 defect gets a regression test named after the issue.

## 13. Traceability

`requirements/traceability-matrix.md` (planned) will map **FR/NFR → user story → acceptance criteria → test cases → code module**. Test functions carry markers with their criterion IDs (e.g. `@pytest.mark.ac("AC-10.1")`), and a small script builds the matrix from those markers, so it never goes stale.

## 14. Reporting

| Report | When | Content |
| --- | --- | --- |
| CI summary | Every run | Pass/fail per stage, coverage numbers, links to artefacts (coverage HTML, Playwright traces) |
| Milestone test note | Each milestone exit | Criteria met, known issues, decisions taken |
| Release test report | v1.0.0 | NFR results (§9), E2E matrix, evaluation summary, open defects (none S1/S2) |

## 15. Risks to testing

| Risk | Mitigation |
| --- | --- |
| E2E flakiness | Seeded data, no real external services, Playwright auto-waits, traces on failure, no blind retries |
| Fake Google Ads drifts from reality | Fixtures re-checked at each API version bump; manual smoke run |
| Synthetic data too kind to the detector (R14) | Stress datasets; honest reporting |
| Slow test suite discourages running it | Unit suite < 30 s; integration parallelised by test database per worker |

# Anometrics — Non-Functional Requirements

> How well the system must work: timeliness, reliability, security, privacy, explainability, performance, testability, portability, observability, accessibility, maintainability, cost, compatibility and data retention. Each requirement is **measurable** and says how it will be checked.

| Field | Value |
| --- | --- |
| Document | `docs/requirements/non-functional-requirements.md` |
| Version | 0.2 (draft — supersedes the NFR list in `02-project-description.md`) |
| Author | Diya Shrivastava |
| Last updated | 2026-12-17 |
| Related | [functional-requirements](functional-requirements.md) · [test-strategy](../testing/test-strategy.md) · [architecture](../architecture/architecture.md) |

---

## 1. How to read this document

Each NFR is written in the form **quality → measurable target → how it is verified**. Targets are for the **demo deployment** (one user, demo datasets of roughly 3–10 accounts, 10–50 campaigns and 120–365 days). They are design targets, **not** measured results; measured values will be recorded in the test and evaluation reports.

Priority uses the same scale as the functional requirements: **P0** MVP, **P1** v1, **P2** nice to have.

## 2. Summary

| ID | Quality | Target (short) | Priority |
| --- | --- | --- | --- |
| NFR-01 | Timeliness | Alert within the run that processes the data; scheduled run finishes within 15 min of trigger | P0 |
| NFR-02 | Reliability / idempotency | Re-running any job gives the same state and no duplicate alerts | P0 |
| NFR-03 | Security | No secrets in repo/logs; all non-public routes authenticated; OWASP-aligned controls | P1 |
| NFR-04 | Data isolation | No user can read or change another account's data | P1 |
| NFR-05 | Explainability | 100% of alerts carry campaign, metric, observed, baseline, window, method | P0 |
| NFR-06 | Performance | Dashboard API p95 ≤ 800 ms on demo data; page interactive ≤ 3 s | P1 |
| NFR-07 | Testability | Detection logic pure and unit-tested; coverage gates in CI | P0 |
| NFR-08 | Portability | One-command local start; same images locally and in cloud | P0 |
| NFR-09 | Observability | Structured logs with run ID; job status visible in UI | P1 |
| NFR-10 | Accessibility | WCAG 2.2 AA for core pages | P1 |
| NFR-11 | Maintainability | Typed, linted, formatted code; layered modules; documented decisions | P0 |
| NFR-12 | Data retention | Keep 400 days of metrics; prune older; keep alerts 2 years | P2 |
| NFR-13 | Cost | Near-zero monthly cost at demo scale; budget alert set | P1 |
| NFR-14 | Compatibility | Latest two versions of Chrome, Edge, Firefox, Safari; 360 px+ widths | P1 |
| NFR-15 | External API lifecycle | Google Ads API version pinned and upgraded before its sunset | P1 |
| NFR-16 | Privacy | Store only aggregated campaign metrics; no end-user personal data | P0 |

---

## 3. Detailed requirements

### NFR-01 — Timeliness · P0
| | |
| --- | --- |
| **Requirement** | An anomaly in a day's data shall be alerted in the **same scheduled run** that first ingests that data (zero-conversion rule) or, for lagged conversion metrics, within `conversion_lag_days` (default 2). |
| **Targets** | (a) Ingest + detect for all demo accounts completes within **15 minutes** of the scheduler trigger. (b) Email is handed to the provider within **2 minutes** of alert creation. |
| **Why** | Same-day detection is the core value (see [problem statement](../03-problem-statement.md#23-cost-of-late-detection-illustrative)). |
| **Verification** | Job duration recorded in `job_runs`; end-to-end test measures alert creation time after a planted spike; evaluation reports detection delay. |

### NFR-02 — Reliability and idempotency · P0
| | |
| --- | --- |
| **Requirement** | Every job shall be safe to re-run. A re-run with the same inputs shall produce the same database state, no duplicate anomalies (unique key `campaign_id, metric_date, metric`), no duplicate alerts (unique key `campaign_id, metric_date`), and no duplicate notifications for an unchanged alert. |
| **Targets** | 0 duplicates after running each job 3 times in a row in the integration test. A job crash mid-run leaves the database consistent (each account processed in its own transaction). Concurrent runs of the same job on the same account are prevented by an advisory lock. |
| **Verification** | Integration tests: triple-run test; kill-mid-run test; parallel-run test. |

### NFR-03 — Security · P1
| | |
| --- | --- |
| **Requirement** | The system shall protect credentials, sessions and data in line with the relevant items of the OWASP Top 10. |
| **Controls** | 1) No secrets in the repository; `.env.example` holds names only; GitHub secret scanning and push protection on. 2) Secrets from environment / Secret Manager; OAuth tokens never logged. 3) Passwords hashed with argon2id. 4) JWT access tokens (15 min) + rotating refresh tokens in `HttpOnly`, `Secure`, `SameSite=Strict` cookies. 5) Login rate limiting / lockout (FR-15). 6) Parameterised SQL only (SQLAlchemy). 7) CORS limited to the frontend origin. 8) Security headers (CSP, HSTS, X-Content-Type-Options, frame-ancestors). 9) Dependency scanning (`pip-audit`, `npm audit`, Dependabot). 10) Least-privilege service accounts for Cloud Run services and jobs. |
| **Verification** | CI security job; integration tests for auth and headers; manual review checklist in the threat model (planned `security/threat-model.md`). |

### NFR-04 — Data isolation · P1
| | |
| --- | --- |
| **Requirement** | Every query that returns or changes account data shall be scoped through `user_accounts`. Account IDs supplied by the client are always checked. |
| **Targets** | 100% of data endpoints covered by a cross-account test (user A requests user B's account, campaign, alert, settings → 404). |
| **Verification** | Parametrised integration test over all data endpoints, generated from the OpenAPI route list so new routes cannot be forgotten. |

### NFR-05 — Explainability · P0
| | |
| --- | --- |
| **Requirement** | Every alert shall state, in plain language, the campaign, metric, observed value, baseline value, baseline window, date and severity, plus one "what to check" line; the alert detail shall show the method, spread, z-score and number of baseline days. |
| **Targets** | 100% of rendered alerts pass the template completeness check; a non-technical reviewer can say what changed and what to check for ≥ 9 of 10 sampled alerts. |
| **Verification** | Unit tests on templates; reviewer exercise recorded in the evaluation report. |

### NFR-06 — Performance · P1
| | |
| --- | --- |
| **Requirement** | The dashboard shall feel responsive on demo data. |
| **Targets** | API p95 latency ≤ **800 ms** for KPI, trend and alert-list endpoints with 50 campaigns × 365 days (≈ 18,000 metric rows), measured on the deployed service after warm-up. Initial page interactive ≤ **3 s** on a typical broadband connection; JS bundle for the initial route ≤ 500 kB compressed. Detect job ≤ 60 s for the same data. |
| **Design support** | Indexes on `(campaign_id, metric_date)`; calculated-metrics view; aggregation in SQL, not Python loops; lazy-loaded Angular routes. |
| **Verification** | Lightweight load test (locust or k6) in a manual pre-release check; Lighthouse report; job duration from `job_runs`. Cold starts on scale-to-zero are recorded separately and are acceptable for a demo. |

### NFR-07 — Testability · P0
| | |
| --- | --- |
| **Requirement** | Detection maths, baseline selection, severity and message rendering shall be pure functions without database or network access. |
| **Targets** | Line coverage ≥ **90%** for `app/detect` and `app/alerts/templates`; ≥ **75%** for the backend overall; frontend services ≥ 70%. CI fails below these. |
| **Verification** | Coverage reports in CI ([test-strategy](../testing/test-strategy.md)). |

### NFR-08 — Portability · P0
| | |
| --- | --- |
| **Requirement** | `docker compose up` shall start PostgreSQL, the API, the frontend and a local scheduler, with demo data seeded by one command. The same container images shall run on Cloud Run. |
| **Targets** | From a fresh clone to a working dashboard in ≤ 3 commands, documented in `deployment/local-setup.md` (planned). Works on Apple silicon and x86-64 (multi-arch images or architecture-neutral bases). |
| **Verification** | CI job builds images; manual fresh-clone check before each release. |

### NFR-09 — Observability · P1
| | |
| --- | --- |
| **Requirement** | All components shall log structured JSON with timestamp, level, component, run ID (jobs) or request ID (API), account ID where relevant, and event name. |
| **Targets** | Every job logs start, per-account result, and end with counts and duration. Failed runs are visible in the UI (FR-20). A failed or missing scheduled run triggers a banner and (in cloud) a log-based alert email to the operator. |
| **Verification** | Integration test asserts log fields; manual check in Cloud Logging. |
| **Verification notes (PR-24)** | Every CLI command logs JSON to standard output. `pipeline_finished` carries `run_id`, `status` and `duration_ms` (acceptance test `test_pipeline_logs_a_structured_finish_event`); a test scans a pipeline run's output for secret values. `deploy/scripts/monitoring.sh` creates the log-based failure metric, the operator email policy and the `/ready` uptime check; see [monitoring-and-logging](../operations/monitoring-and-logging.md). Cloud check: break the job on purpose and confirm the email. |

### NFR-10 — Accessibility · P1
| | |
| --- | --- |
| **Requirement** | Core pages (login, dashboard, alert list, alert detail, settings) shall meet **WCAG 2.2 level AA** where it applies. |
| **Targets** | Text contrast ≥ 4.5:1; all controls keyboard reachable with visible focus; severity shown by text and icon, not colour alone; charts have a text summary and a data table toggle; form errors announced to screen readers. |
| **Verification** | axe-core checks in end-to-end tests; manual keyboard-only walkthrough. |

### NFR-11 — Maintainability · P0
| | |
| --- | --- |
| **Requirement** | Code shall be readable, typed and consistently structured. |
| **Targets** | Backend: `ruff` (lint + format) and `mypy --strict` on `app/` pass in CI. Frontend: ESLint + Prettier, TypeScript `strict` mode. Layered backend modules (`api`, `services`, `repositories`, `sources`, `detect`, `alerts`, `jobs`). Every significant design choice recorded in the [decision log](../planning/decision-log.md). Conventional commit messages. |
| **Verification** | CI lint/type jobs; PR checklist. |

### NFR-12 — Data retention · P2
| | |
| --- | --- |
| **Requirement** | Keep daily metrics for 400 days (enough for year-on-year views later), anomalies and alerts for 2 years, job runs for 90 days. |
| **Verification** | Retention job with integration test (`test_retention_windows`); runs weekly (Sundays) inside the pipeline and by hand with `anometrics retention run`; documented in [operations/runbook.md](../operations/runbook.md). |

### NFR-13 — Cost · P1
| | |
| --- | --- |
| **Requirement** | Running the demo deployment should cost close to nothing per month. |
| **Targets** | Cloud Run services scale to zero; jobs run once a day; images kept small (multi-stage builds); a Google Cloud **billing budget alert** configured before the first deploy. Database hosting option chosen after a cost check (open decision OD1). |
| **Verification** | Monthly billing check; cost notes in [deployment/cost-and-quotas.md](../deployment/cost-and-quotas.md). The budget (50 / 90 / 100 % email alerts) is created by `deploy/scripts/budget.sh`; the rolling `demo_live` dataset is generated inside the daily job, so it costs no storage or extra service. |

### NFR-14 — Compatibility · P1
| | |
| --- | --- |
| **Requirement** | The dashboard shall work in the latest two versions of Chrome, Edge, Firefox and Safari, on screens 360 px wide and up (alert list and alert detail usable on a phone, since alert emails link to them). |
| **Verification** | Playwright end-to-end tests on Chromium, Firefox and WebKit; manual phone check. |

### NFR-15 — External API lifecycle · P1
| | |
| --- | --- |
| **Requirement** | The Google Ads API version shall be pinned in configuration and the client library version pinned in the lockfile. The project shall move to a newer API version before the pinned version's announced sunset. |
| **Why** | The Google Ads API now ships frequent releases, and each major version is available for roughly a year. |
| **Verification** | Version recorded in `configuration.md` (planned); a monthly reminder in the runbook to check the release notes and sunset schedule; integration tests run against fixtures for the pinned version. |

### NFR-16 — Privacy · P0
| | |
| --- | --- |
| **Requirement** | Anometrics shall store only **aggregated, campaign-level** metrics and account metadata. It shall not store search terms, user lists, customer data or any personal data of people who saw or clicked ads. User records hold only email, password hash and timestamps. |
| **Rules** | Real (non-test) ad accounts are used only with the account owner's written permission and read-only access. Demo screenshots use synthetic data. |
| **Verification** | Schema review (no such columns exist); PR checklist item. |

---

## 4. Quality attribute trade-offs

| Trade-off | Choice for v1 | Reason |
| --- | --- | --- |
| Timeliness vs false alarms (conversion lag) | Lag general conversion checks by 2 days; zero-conversion rule runs next morning | Catches the costliest failure fast without alerting on normal late conversions |
| Cost vs performance (scale to zero) | Accept cold starts | Demo scale; cost matters more |
| Simplicity vs accuracy (z-score vs ML) | z-score / MAD first | Explainable; measured before anything more complex is added |
| Security vs convenience (no public sign-up) | CLI-created users | Removes abuse surface for a public demo |

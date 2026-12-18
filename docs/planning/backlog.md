# Anometrics — Product Backlog

> Every piece of work needed for v1, as prioritised backlog items linked to stories, requirements, milestones and PRs. This file is the planning snapshot; the GitHub Projects board is the live state (each `AN-xxx` becomes an issue).

| Field | Value |
| --- | --- |
| Document | `docs/planning/backlog.md` |
| Version | 0.1 (draft) |
| Author | Diya Shrivastava |
| Last updated | 2026-12-17 |
| Related | [development-plan](development-plan.md) · [user-stories](../requirements/user-stories.md) · [functional-requirements](../requirements/functional-requirements.md) |

---

## 1. Conventions

| Field | Values |
| --- | --- |
| **Type** | `feat` feature · `tech` technical enabler · `test` · `docs` · `ops` · `spike` (time-boxed investigation) |
| **Priority (MoSCoW)** | **M** must (P0/P1) · **S** should · **C** could (P2) · **W** won't in v1 |
| **Size** | S ≈ ½ day · M ≈ 1–2 days · L ≈ 3–4 days (at ~10–15 h/week) |
| **Status** | To do · In progress · Done · Moved (to v1.1) |

Ordering inside each milestone is the intended build order.

---

## 2. Backlog by milestone

### M0 — Foundation (PR-01 – PR-03)

| ID | Type | Item | Links | Prio | Size | PR | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AN-001 | tech | Monorepo scaffold, licence, `.gitignore`, `.editorconfig`, PR/issue templates | NFR-11 | M | S | PR-01 | To do |
| AN-002 | docs | README stub with pitch, stack, docs index link | — | M | S | PR-01 | To do |
| AN-003 | tech | Backend skeleton: FastAPI `/health`, `uv`, settings class, structlog | NFR-09 | M | S | PR-02 | To do |
| AN-004 | tech | Backend quality gates: ruff, mypy strict, pytest, coverage, import-linter contracts | NFR-07, NFR-11 | M | M | PR-02 | To do |
| AN-005 | ops | GitHub Actions CI (backend job), branch protection, secret scanning + push protection | NFR-03 | M | S | PR-02 | To do |
| AN-006 | tech | Angular skeleton (strict TS), ESLint, Prettier, unit tests; CI frontend job | NFR-11 | M | M | PR-03 | To do |
| AN-007 | tech | `docker-compose.yml`: Postgres, API, frontend, mailpit | NFR-08 | M | S | PR-03 | To do |
| AN-008 | ops | One-time setup: Google Cloud project, enable Google Ads API, OAuth client, test manager + client accounts, refresh token (in parallel) | FR-01 | M | M | — | To do |

### M1 — Data foundation (PR-04 – PR-06)

| ID | Type | Item | Links | Prio | Size | PR | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AN-010 | tech | SQLAlchemy models + Alembic: accounts, campaigns, daily_metrics, detection_settings, settings_history, job_runs, users, user_accounts | FR-05, FR-06 | M | M | PR-04 | To do |
| AN-011 | tech | `v_campaign_daily` view + DB roles (migrator/app) | DF-1, NFR-03 | M | S | PR-04 | To do |
| AN-012 | feat | Manifest JSON Schema + validator V1–V11 + `data validate` CLI | US-06, FR-04 | M | M | PR-05 | To do |
| AN-013 | feat | CSV dataset adapter with column map, micros conversion, `--as-of` | US-06, FR-04 | M | M | PR-05 | To do |
| AN-014 | feat | Ingest job: plan per account time zone, fetch, idempotent upsert with revision | US-05, US-07, FR-05 | M | L | PR-06 | To do |
| AN-015 | feat | Gap-filling after successful fetch; `first_active_date` maintenance | US-08, FR-17 | M | M | PR-06 | To do |
| AN-016 | feat | Metadata sync (names, status, status change date) | US-27, FR-23 | M | S | PR-06 | To do |
| AN-017 | feat | `job_runs` records (parent/child), advisory locks, `ingest` CLI | US-09, FR-06, NFR-02 | M | M | PR-06 | To do |
| AN-018 | test | Ingest integration tests: triple-run, revision, gap-fill guarded by status, lock | NFR-02 | M | M | PR-06 | To do |

### M2 — Detection (PR-07 – PR-10)

| ID | Type | Item | Links | Prio | Size | PR | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AN-020 | feat | Synthetic generator: profiles, seasonality, trend, noise, budget cap, seed | US-28, FR-25 | M | L | PR-07 | To do |
| AN-021 | feat | Anomaly injection (9 types), lag snapshots, labels.csv, checksum write-back | US-28, FR-25 | M | M | PR-07 | To do |
| AN-022 | docs | `synthetic_v1` manifest (3 accounts, 12 campaigns, 15 anomalies) + `data/README.md` | FR-25 | M | S | PR-07 | To do |
| AN-023 | feat | Pure baseline selection (clean days, exclusion cap, min history, inactive days) | US-10, FR-07 | M | M | PR-08 | To do |
| AN-024 | feat | Pure scoring: z-score, MAD, floors, ratio, direction | US-10, FR-07 | M | M | PR-08 | To do |
| AN-025 | test | Property-based tests (scale/shift invariance, no look-ahead, flat series → no anomalies) | NFR-07 | M | M | PR-08 | To do |
| AN-026 | feat | Minimum-volume rules + skip reasons | US-12, FR-08 | M | S | PR-09 | To do |
| AN-027 | feat | Severity rules (direction table, critical conditions) | FR-08 | M | S | PR-09 | To do |
| AN-028 | feat | Zero-conversion rule + interaction with general conversion rule | US-11, FR-18 | M | M | PR-09 | To do |
| AN-029 | feat | Re-scoring dirty dates; retractions | FR-07 rule 6 | M | M | PR-09 | To do |
| AN-030 | tech | Migrations: anomalies, alerts, alert_events, notifications, campaign_mutes | FR-09, FR-19 | M | S | PR-10 | To do |
| AN-031 | feat | Detect job + grouping into alerts + in-app notification creation; `detect`, `pipeline` CLI | US-14, US-16, FR-09, FR-10, FR-19 | M | L | PR-10 | To do |
| AN-032 | spike | Check public ads datasets against criteria C1–C7 (time-box 3 h) → OD5 | OD5 | S | S | — | To do |

### M3 — API (PR-11 – PR-12)

| ID | Type | Item | Links | Prio | Size | PR | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AN-040 | tech | Problem-details error handling, request IDs, pagination helpers | api-design §4–5 | M | S | PR-11 | To do |
| AN-041 | feat | `/accounts`, `/accounts/{id}`, `/kpis`, `/campaigns` | US-20, FR-12 | M | M | PR-11 | To do |
| AN-042 | feat | `/campaigns/{id}/series` using the detect library for baseline band | US-21, FR-13 | M | M | PR-11 | To do |
| AN-043 | feat | `/alerts` list (filters, sort, paging) and `/alerts/{id}` detail | US-22, US-23, FR-14 | M | M | PR-12 | To do |
| AN-044 | feat | `/notifications` list + read | FR-10 | M | S | PR-12 | To do |
| AN-045 | tech | OpenAPI export in CI + TypeScript client generation check | api-design §8 | M | S | PR-12 | To do |

### M4 — MVP dashboard (PR-13 – PR-16)

| ID | Type | Item | Links | Prio | Size | PR | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AN-050 | spike | Choose chart library (band + markers + accessibility + bundle size) → OD3 | OD3 | M | S | — | To do |
| AN-051 | feat | App shell, routing, layout, account switcher, error toasts | US-02 | M | M | PR-13 | To do |
| AN-052 | feat | Overview: KPI cards, campaign table, latest alerts | US-20 | M | M | PR-14 | To do |
| AN-053 | feat | Trend chart component with baseline band, anomaly markers, table toggle | US-21, NFR-10 | M | L | PR-15 | To do |
| AN-054 | feat | Alert list with URL filters; alert detail; notifications panel | US-22, US-23 | M | L | PR-16 | To do |
| AN-055 | docs | MVP demo recording + CHANGELOG + tag v0.1.0 | — | M | S | PR-16 | To do |

### M5 — Product completeness (PR-17 – PR-20)

| ID | Type | Item | Links | Prio | Size | PR | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AN-060 | feat | `users add` CLI, argon2id hashing, login, lockout (`login_attempts`) | US-01, FR-15 | M | M | PR-17 | To do |
| AN-061 | feat | Refresh-token rotation with family revocation, logout | US-03, FR-15 | M | M | PR-17 | To do |
| AN-062 | feat | `Scope` dependency on all data routes; 404 for out-of-scope | US-02, NFR-04 | M | S | PR-17 | To do |
| AN-063 | test | Cross-account suite generated from route list | NFR-04 | M | M | PR-17 | To do |
| AN-064 | feat | Angular login page, auth service, interceptor (refresh + retry once), guards | US-01, US-03 | M | M | PR-17 | To do |
| AN-065 | feat | Alert status workflow, notes, events, bulk endpoint + UI | US-17, FR-11 | M | M | PR-18 | To do |
| AN-066 | feat | Campaign mute (API + UI + notify skip) | US-18, FR-21 | C | S | PR-18 | To do |
| AN-067 | feat | Unread count badge + polling | US-19, FR-24 | C | S | PR-18 | To do |
| AN-068 | feat | Settings API + validation + history; settings page | US-13, US-24, FR-16 | M | M | PR-19 | To do |
| AN-069 | spike | Choose email provider (transactional API vs SMTP) → OD2 | OD2 | M | S | — | To do |
| AN-070 | feat | Alert templates (headline, what-to-check, details, email text/HTML) with golden tests | US-15, NFR-05 | M | L | PR-20 | To do |
| AN-071 | feat | Mailer with retries; email notifications; severity-increase rule | US-15, US-16, FR-10, FR-19 | M | M | PR-20 | To do |

### M6 — Google Ads + operations (PR-21 – PR-22)

| ID | Type | Item | Links | Prio | Size | PR | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AN-080 | feat | Google Ads adapter: client from env + pinned version, GAQL queries, mapping | US-04, US-05, FR-01, FR-02 | M | M | PR-21 | To do |
| AN-081 | feat | Error classification, backoff with jitter, quota handling | FR-03 | M | M | PR-21 | To do |
| AN-082 | test | Fake GoogleAdsService fixtures (empty, mid-stream failure, 429×2, quota, auth) | FR-03 | M | M | PR-21 | To do |
| AN-083 | feat | `accounts add --google-ads` CLI | US-04 | M | S | PR-21 | To do |
| AN-084 | ops | Manual smoke run against the test account; record result | US-04 | M | S | — | To do |
| AN-085 | feat | `/job-runs`, `/status`, jobs page, stale-data banner | US-25, FR-20 | M | M | PR-22 | To do |
| AN-086 | feat | `backfill` with ordered re-scoring and `--dry-run`; admin endpoints | US-26, FR-22 | M | M | PR-22 | To do |

### M7 — Cloud (PR-23 – PR-24)

| ID | Type | Item | Links | Prio | Size | PR | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AN-090 | spike | Database hosting cost check → OD1; frontend hosting → OD4 | OD1, OD4 | M | S | — | To do |
| AN-091 | ops | Production Dockerfiles (multi-stage, non-root), nginx with CSP | NFR-03, NFR-08 | M | M | PR-23 | To do |
| AN-092 | ops | Artifact Registry, Cloud Run services + job, service accounts (least privilege) | NFR-03 | M | M | PR-23 | To do |
| AN-093 | ops | Cloud Scheduler trigger; Secret Manager wiring | FR-02 | M | S | PR-23 | To do |
| AN-094 | ops | Deploy workflow with Workload Identity Federation + migration step | NFR-03 | M | M | PR-23 | To do |
| AN-095 | ops | Log-based failure alert, billing budget alert | NFR-09, NFR-13 | M | S | PR-24 | To do |
| AN-096 | feat | Retention step | NFR-12 | C | S | PR-24 | To do |
| AN-097 | feat | `demo_live` rolling synthetic dataset for the public demo | data-sources §3.3 | M | M | PR-24 | To do |

### M8 — Evaluation and release (PR-25 – PR-26)

| ID | Type | Item | Links | Prio | Size | PR | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AN-100 | feat | `evaluate` command: replay, matching, metrics, grid, outputs | US-29, FR-26 | M | L | PR-25 | To do |
| AN-101 | docs | Additional manifests: seasonal, small, shift | data-sources §3.3 | M | S | PR-25 | To do |
| AN-102 | docs | Evaluation report; choose defaults; record decision | PRD §8 | M | M | PR-25 | To do |
| AN-103 | test | Playwright E2E on Chromium/Firefox/WebKit + axe checks | NFR-10, NFR-14 | M | M | PR-26 | To do |
| AN-104 | test | Security checks: headers test, pip-audit, npm audit, Dependabot | NFR-03 | M | S | PR-26 | To do |
| AN-105 | test | Performance check (load test + Lighthouse) | NFR-06 | S | S | PR-26 | To do |
| AN-106 | docs | Deployment guide, configuration, runbook, troubleshooting, user guide | PRD §9 | M | M | PR-26 | To do |
| AN-107 | docs | Alert readability review with a non-technical reader | NFR-05 | M | S | — | To do |
| AN-108 | docs | Demo video, résumé entries, interview defence notes; tag v1.0.0 | O5 | M | M | PR-26 | To do |

---

## 3. Won't do in v1 (parking lot)

| ID | Item | Why parked | Possible version |
| --- | --- | --- | --- |
| AN-900 | Same-weekday baseline option | Decide from evaluation | v1.1 |
| AN-901 | Slack / webhook alerts | Email + in-app first | v1.1 |
| AN-902 | Ad-group level detection | Noise and scope | v2 |
| AN-903 | Hourly data | Cost and noise | v2 |
| AN-904 | Meta / Microsoft Ads adapters | One platform first | v2 |
| AN-905 | Change-history-based root cause hints | Needs change-event data | v2 |
| AN-906 | Forecast-based detection (Prophet/ARIMA) comparison | Explainability first | v1.1 experiment |
| AN-907 | Row-level security in PostgreSQL | Repository scoping is enough for v1 | v2 |
| AN-908 | Pausing campaigns automatically | Read-only by design | Not planned |

## 4. Totals

| Milestone | Items | Must | Should | Could |
| --- | --- | --- | --- | --- |
| M0 | 8 | 8 | 0 | 0 |
| M1 | 9 | 9 | 0 | 0 |
| M2 | 13 | 12 | 1 | 0 |
| M3 | 6 | 6 | 0 | 0 |
| M4 | 6 | 6 | 0 | 0 |
| M5 | 12 | 10 | 0 | 2 |
| M6 | 7 | 7 | 0 | 0 |
| M7 | 8 | 7 | 0 | 1 |
| M8 | 9 | 8 | 1 | 0 |
| **Total** | **78** | **73** | **2** | **3** |

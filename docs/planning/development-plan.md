# Anometrics — Development Plan

> How Anometrics will be built: working assumptions, milestones M0–M8 with goals and exit criteria, the PR-by-PR build order, the Git workflow, the weekly routine, the critical path, buffers and how progress is tracked.

| Field | Value |
| --- | --- |
| Document | `docs/planning/development-plan.md` |
| Version | 0.1 (draft) |
| Author | Diya Shrivastava |
| Last updated | 2026-12-17 |
| Related | [backlog](backlog.md) · [risk-register](risk-register.md) · [decision-log](decision-log.md) · [test-strategy](../testing/test-strategy.md) · [PRD §12](../requirements/PRD.md#12-release-plan-summary) |

---

## 1. Planning assumptions

| # | Assumption | If it turns out wrong |
| --- | --- | --- |
| PA-1 | About **10–15 focused hours per week**, alongside coursework | Stretch the calendar; never cut tests or docs |
| PA-2 | **10 build weeks + 1 buffer week** | Use the buffer first, then move P2 items to v1.1 |
| PA-3 | Solo developer; every change still goes through a PR with CI | — |
| PA-4 | Google Cloud and Google Ads API setup (one-time) fits in week 1–2 in parallel with coding | CSV path is built first anyway; Google Ads work moves later without blocking |
| PA-5 | Exam or deadline weeks are planned as **half weeks** | Mark them in the tracker at the start |

"Week 1" is the week development starts; dates are filled in the tracker when the start date is fixed.

## 2. Milestones overview

```mermaid
gantt
    title Anometrics v1 build plan (dates illustrative, assuming a start on Mon 4 Jan 2027)
    dateFormat YYYY-MM-DD
    axisFormat %d %b
    tickInterval 1week
    section Foundation
    M0 Repo, CI, skeletons            :m0, 2027-01-04, 7d
    section Data
    M1 Schema + dataset ingest        :m1, after m0, 7d
    M2 Generator + detection engine   :m2, after m1, 14d
    section Product
    M3 API read endpoints             :m3, after m2, 7d
    M4 MVP dashboard (v0.1.0)         :crit, m4, after m2, 14d
    M5 Auth, alerts workflow, email   :m5, after m4, 7d
    section Integration and delivery
    M6 Google Ads source + ops        :m6, after m5, 7d
    M7 Cloud Run + CI/CD              :m7, after m6, 7d
    M8 Evaluation + hardening (v1.0)  :crit, m8, after m7, 7d
    Buffer                            :b, after m8, 7d
```

| Milestone | Weeks | Goal | Key outputs | Exit criteria |
| --- | --- | --- | --- | --- |
| **M0 Foundation** | 1 | A repo where every push is linted, type-checked and tested | Monorepo, backend + frontend skeletons, CI, docker compose with Postgres | CI green on `main`; `docker compose up` shows "hello" API and Angular page |
| **M1 Data foundation** | 2 | Data can be loaded correctly and safely | Migrations, manifest validator, CSV adapter, ingest job with upsert, lookback, gap-fill, run log, locks | AC-06.x, AC-07.x, AC-08.x, AC-09.1 pass |
| **M2 Detection** | 3–4 | The engine flags the right days | Synthetic generator + labels, pure detect library, detect job, anomalies and grouped alerts | AC-10.x – AC-14.1, AC-16.1, AC-28.x pass; property tests pass |
| **M3 API** | 5 | Everything the dashboard needs is served | KPIs, campaigns, series, alerts endpoints; problem details; OpenAPI | Integration tests for each endpoint; OpenAPI published |
| **M4 MVP** | 5–6 | **A planted spike shows as an alert on a local dashboard** | Angular shell, overview, campaign chart, alerts list/detail, in-app notifications | MVP demo recorded; tag **v0.1.0** |
| **M5 Product completeness** | 7 | Safe multi-user product with real alert workflow | Auth, scope checks, status workflow, mutes, settings, email | AC-01 – AC-03, AC-15 – AC-19, AC-13.x, AC-24.x pass; cross-account suite green |
| **M6 Google Ads + ops** | 8 | Live API path and operator tools | Google Ads adapter, error handling, `accounts add`, job status page, banner, backfill | AC-04.x, AC-05.x, AC-25.x, AC-26.x pass; manual smoke on test account |
| **M7 Cloud** | 9 | Runs by itself in Google Cloud every morning | Prod images, Cloud Run services + job, Scheduler, Secret Manager, WIF deploy, migrations step, budget alert | Scheduled run succeeds 3 mornings in a row on `demo_live` data |
| **M8 Evaluation + release** | 10 | Evidence-based defaults and a polished v1 | Evaluation command + report, defaults chosen, E2E + a11y + security checks, docs complete, demo video | PRD release criteria met; tag **v1.0.0** |
| **Buffer** | 11 | Absorb slippage | — | — |

---

## 3. PR-by-PR build order

Each PR is small enough to review in one sitting, leaves `main` working, and updates its docs in the same PR. Branch names follow `type/short-name`. The file-by-file detail for every PR (files added and changed, what works at the end, how to test it) is in [PR_plan.md](PR_plan.md).

### M0 — Foundation
| PR | Branch | Contents | Stories / FRs | Docs touched |
| --- | --- | --- | --- | --- |
| PR-01 | `chore/repo-scaffold` | Folders, README stub, LICENSE, `.gitignore`, `.editorconfig`, `CONTRIBUTING.md`, PR template, issue templates | — | README, CONTRIBUTING |
| PR-02 | `ci/backend-skeleton` | FastAPI app with `/health`, `uv` project, ruff, mypy, pytest, import-linter; CI job | NFR-07, NFR-11 | test-strategy |
| PR-03 | `ci/frontend-skeleton` | Angular app (strict), ESLint, Prettier, unit test runner; CI job; `docker-compose.yml` with Postgres + mailpit | NFR-08 | local-setup (draft) |

### M1 — Data foundation
| PR | Branch | Contents | Stories / FRs |
| --- | --- | --- | --- |
| PR-04 | `db/initial-schema` | SQLAlchemy models, Alembic revisions for users…job_runs, `v_campaign_daily`, two DB roles | FR-05, FR-06, DF-1 |
| PR-05 | `data/manifest-validator` | Manifest JSON Schema, validator (V1–V11), CSV adapter, `data validate` CLI | US-06, FR-04 |
| PR-06 | `ingest/job` | Ingest job: plan, fetch via adapter, upsert with revision, lookback, gap-fill, metadata sync, advisory lock, `job_runs`, `ingest` CLI | US-05 – US-09, US-27, FR-05, FR-06, FR-17, FR-23 |

### M2 — Detection
| PR | Branch | Contents | Stories / FRs |
| --- | --- | --- | --- |
| PR-07 | `data/synthetic-generator` | Generator, profiles, anomaly injection (all 9 types), lag snapshots, labels, checksum; `synthetic_v1` manifest | US-28, FR-25 |
| PR-08 | `detect/scoring-core` | Pure baseline selection, z-score/MAD, floors, ratio, direction; unit + property tests | US-10, FR-07 |
| PR-09 | `detect/rules-severity` | Minimum volume, min history, severity, zero-conversion rule, retractions | US-11, US-12, US-14, FR-08, FR-09, FR-18 |
| PR-10 | `detect/job-and-alerts` | Detect job, anomalies + alerts + alert_events tables, grouping, in-app notification creation, `detect` and `pipeline` CLI | US-16 (partial), FR-19, FR-10 (in-app) |

### M3 — API
| PR | Branch | Contents | Stories / FRs |
| --- | --- | --- | --- |
| PR-11 | `api/dashboard-endpoints` | `/accounts`, `/kpis`, `/campaigns`, `/series` (series uses the detect library), problem-details errors, temporary dev "single user" scope | US-20, US-21, FR-12, FR-13 |
| PR-12 | `api/alerts-endpoints` | `/alerts` list/detail with filters/sort/paging, `/notifications` | US-22, US-23, FR-14 |

### M4 — MVP dashboard
| PR | Branch | Contents | Stories / FRs |
| --- | --- | --- | --- |
| PR-13 | `web/app-shell` | Routing, layout, generated API client, account switcher, error toasts | US-02 (UI) |
| PR-14 | `web/overview` | KPI cards, campaign table, latest alerts | US-20 |
| PR-15 | `web/trend-chart` | Chart wrapper (OD3), baseline band, anomaly markers, table toggle | US-21 |
| PR-16 | `web/alerts` | Alert list (filters in URL), alert detail, in-app notifications panel; **tag v0.1.0** | US-22, US-23 |

### M5 — Product completeness
| PR | Branch | Contents | Stories / FRs |
| --- | --- | --- | --- |
| PR-17 | `auth/login-and-scope` | Users CLI, login, refresh rotation, logout, lockout, `Scope` dependency on all routes, cross-account test suite; Angular login + interceptor | US-01 – US-03, FR-15, NFR-04 |
| PR-18 | `alerts/workflow` | Status transitions, notes, bulk, alert events UI, mutes, unread count | US-17 – US-19, FR-11, FR-21, FR-24 |
| PR-19 | `settings/detection-and-channels` | Settings API + UI + history, validation | US-13, US-24, FR-16 |
| PR-20 | `notify/email` | Templates (golden tests), mailer with retries, email notifications, severity-increase rule (OD2) | US-15, US-16, FR-10, FR-19 |

### M6 — Google Ads + operations
| PR | Branch | Contents | Stories / FRs |
| --- | --- | --- | --- |
| PR-21 | `sources/google-ads` | Adapter, GAQL, mapping, error classification, backoff, fake service fixtures, `accounts add --google-ads` | US-04, US-05, FR-01 – FR-03 |
| PR-22 | `ops/status-and-backfill` | `/job-runs`, `/status`, stale banner, jobs page, `backfill` with dry run, admin endpoints | US-25, US-26, FR-20, FR-22 |

### M7 — Cloud
| PR | Branch | Contents | Decisions |
| --- | --- | --- | --- |
| PR-23 | `deploy/cloud-run` | Production Dockerfiles, nginx config + CSP, Artifact Registry, Cloud Run services + job, Scheduler, Secret Manager, Workload Identity Federation, deploy workflow with migration step | OD1, OD4 |
| PR-24 | `ops/observability-retention` | Structured logging checks, log-based failure alert, retention step, billing budget alert, `demo_live` rolling dataset | NFR-09, NFR-12, NFR-13 |

### M8 — Evaluation and release
| PR | Branch | Contents | Stories / FRs |
| --- | --- | --- | --- |
| PR-25 | `eval/grid-and-report` | `evaluate` command, grid, metrics, experiment log, evaluation report; chosen defaults recorded as a decision | US-29, FR-26 |
| PR-26 | `release/v1-hardening` | Playwright E2E suite on 3 engines, axe checks, security headers test, performance check, docs completion, demo video link; **tag v1.0.0** | NFR-03, NFR-06, NFR-10, NFR-14 |

**Total: 26 PRs.**

---

## 4. Critical path

```
PR-04 schema → PR-06 ingest → PR-08/09 detect core → PR-10 detect job → PR-11/12 API → PR-16 alerts UI (MVP)
      → PR-17 auth → PR-23 cloud deploy → PR-25 evaluation → PR-26 release
```

Off the critical path (can move if needed): PR-07 runs in parallel with PR-08; PR-21 Google Ads can slip without blocking cloud deployment (the demo runs on `demo_live` data); PR-18/19 polish items; P2 features (mutes, unread count).

## 5. Git workflow

| Item | Rule |
| --- | --- |
| Branching | Short-lived feature branches from `main`; one PR per row in §3 |
| Commits | Conventional Commits: `feat(detect): add MAD scoring`, `fix(ingest): keep unknown days unfilled`, `docs(api): document /series` |
| PR checklist | Linked story/FR · tests added · docs updated · no secrets · screenshots for UI · migration has downgrade |
| Merge | Squash merge after CI green; PR title becomes the commit message |
| Protection | `main` protected: CI required, linear history, no force push |
| Tags | `v0.1.0` (MVP), `v1.0.0` (release); GitHub Releases with notes from `CHANGELOG.md` |
| Secrets | Push protection and secret scanning on; `.env` ignored |

## 6. Definition of Ready (before starting a PR)

- Stories and acceptance criteria for the PR exist and are clear.
- Any blocking decision (e.g. OD3 before PR-15) is made and logged.
- Test approach is known (which levels, which fixtures).

Definition of Done: see [acceptance-criteria §1](../requirements/acceptance-criteria.md#1-definition-of-done-applies-to-every-story).

## 7. Weekly routine

| When | Activity | Output |
| --- | --- | --- |
| Start of week (30 min) | Pick backlog items for the week; check risks with triggers | Updated board |
| Each session | Work on one PR; keep it green | Commits |
| Mid-week (15 min) | Check scope vs time; move items if needed | Board notes |
| End of week (45 min) | Demo to yourself (or a friend) on the local stack; update CHANGELOG, risk register, decision log; write a 5-line progress note | Weekly note in `docs/planning/progress-log.md` (planned) |

## 8. Tracking

- **GitHub Projects** board with columns *Backlog → Ready → In progress → In review → Done*; one issue per backlog item (`AN-xxx`), labelled with milestone and epic.
- Milestones in GitHub match M0–M8 for burn-down.
- The [backlog](backlog.md) file is the planning snapshot; the GitHub board is the live state.

## 9. Buffers and fallback plan

| If behind by… | Do |
| --- | --- |
| < 1 week at M4 | Use the buffer week later; keep scope |
| 1–2 weeks at M5 | Move FR-21 (mute) and FR-24 (unread count) to v1.1 |
| 2+ weeks at M6 | Ship v1 with Google Ads adapter tested via fixtures + one manual smoke run; document the gap |
| Cloud blockers at M7 | Release v1 with local Docker demo + recorded video; deploy in v1.1 |

Never cut: tests for detection, cross-account isolation tests, secrets hygiene, the evaluation report.

## 10. Milestone demo checklist

| Milestone | Demo |
| --- | --- |
| M1 | Load `synthetic_v1` with `--as-of`, show `daily_metrics` and a `job_runs` row; re-run shows no changes |
| M2 | Replay February; show the A01 spike stored as a critical anomaly and grouped alert |
| M4 | Open the dashboard, see the spike on the chart, open the alert detail |
| M5 | Log in as Meera, receive the email in mailpit, acknowledge the alert; Arjun cannot see Meera's account |
| M6 | Connect the test account; show synced campaigns and a `succeeded` run with zero metric rows; force an auth failure and show the banner |
| M7 | Scheduled run in Cloud Run at 06:30; email received; dashboard on the public URL |
| M8 | Evaluation table; chosen defaults; full E2E suite green |

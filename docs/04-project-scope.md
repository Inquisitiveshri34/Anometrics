# Anometrics — Project Scope

> Exactly what v1 will and will not do, the constraints it is built under, the assumptions it depends on, and how scope changes are handled.

| Field | Value |
| --- | --- |
| Document | `docs/04-project-scope.md` |
| Version | 0.1 (draft) |
| Status | Draft |
| Author | Diya Shrivastava |
| Last updated | 2026-12-17 |
| Related | [03-problem-statement](03-problem-statement.md) · [PRD](requirements/PRD.md) · [roadmap (planned)](planning/development-plan.md) |

---

## 1. Scope statement

Anometrics v1 is a **single-tenant web application** that, once a day, **ingests campaign-level daily metrics** from one data source at a time (the Google Ads API or a manifest-described CSV dataset), **stores** them in PostgreSQL, **detects anomalies** per campaign against a rolling baseline, **sends alerts** by email and in-app notification with a plain-language explanation, and **displays** KPIs, trends and alert history in an Angular dashboard, deployed with Docker, GitHub Actions and Google Cloud Run.

---

## 2. In scope (v1)

### 2.1 Product features

| Area | Included in v1 | Linked requirements |
| --- | --- | --- |
| **Accounts and access** | Email + password login; users linked to one or more ad accounts; each user sees only linked accounts | FR-15, NFR-03, NFR-04 |
| **Data sources** | Google Ads API (test account, read-only reporting); CSV dataset described by a manifest (synthetic or public) | FR-01 – FR-04 |
| **Granularity** | Campaign level, one row per campaign per day | FR-02 |
| **Metrics** | Impressions, clicks, cost, conversions, conversion value; calculated CTR, CPC, CVR, CPA | FR-02, FR-07 |
| **Ingestion** | Daily scheduled run; 3-day lookback re-ingest; idempotent upsert; gap-filling for zero days; run audit log | FR-05, FR-06, FR-17 |
| **Detection** | Rolling-baseline z-score (default) and median/MAD (option); minimum-volume rules; zero-conversion rule; severity levels | FR-07 – FR-09, FR-18 |
| **Alerts** | One alert per campaign per day grouping related anomalies; email + in-app; acknowledge / dismiss / false-positive | FR-10, FR-11, FR-19 |
| **Dashboard** | KPI cards with period comparison; per-campaign trend chart with baseline band and anomaly markers; alert history with filters; settings page; job run status | FR-12 – FR-14, FR-16, FR-20 |
| **Settings** | Per-account baseline window, threshold, method, minimum volume, channels; campaign mute | FR-16, FR-21 |
| **Operations** | Manual re-run and backfill commands; structured logs; health endpoints | FR-22, NFR-09 |
| **Evaluation** | Synthetic data generator, anomaly injector, evaluation script and report | [dataset-manifest-spec](data/dataset-manifest-spec.md) |

### 2.2 Engineering deliverables

- Monorepo with `backend/` (FastAPI, Python), `frontend/` (Angular, TypeScript), `deploy/`, `scripts/`, `data/`, `docs/`.
- Database migrations (Alembic), seed script, local stack via `docker compose`.
- Automated tests (unit, integration, end-to-end smoke) and GitHub Actions CI/CD.
- Deployment to Cloud Run (API + frontend services, ingest and detect as Cloud Run Jobs triggered by Cloud Scheduler).
- Full documentation set listed in the README.

---

## 3. Out of scope (v1)

| Item | Why it is out | Where it might go |
| --- | --- | --- |
| **Changing anything in the ad account** (pausing campaigns, editing bids or budgets) | Write access is risky; the goal is to inform, not act | v2 idea, behind explicit confirmation |
| **Ad-group, keyword or ad-level detection** | Many more rows; more noise; campaign level answers the core question | v2 |
| **Hourly or real-time data** | Daily is enough for the target problem; hourly adds cost and noise | v2 |
| **Other ad platforms** (Meta, LinkedIn, Microsoft Ads) | One integration done well is better than three done halfway | v2 via the source-adapter interface |
| **Forecasting / ML models** (Prophet, ARIMA, Isolation Forest) | Harder to explain; baseline methods first, ML compared later | v1.1 experiment, v2 feature |
| **Root-cause analysis** ("this happened because of change X") | Needs change-history data and much more logic | v2 (could read the account's change history) |
| **Multi-tenant SaaS, billing, teams and roles** | Not needed for a portfolio project | Not planned |
| **Mobile app, SMS, WhatsApp, Slack alerts** | Email + in-app covers v1 | v1.1 for Slack/webhook |
| **Generative-AI explanations** | Templates are predictable and testable; v1 avoids made-up explanations | v2 experiment with strict grounding |
| **Production client data without written permission** | Privacy and ethics | Only with explicit consent, read-only |

---

## 4. Constraints

| Type | Constraint | Effect on design |
| --- | --- | --- |
| **Data** | Google Ads **test accounts do not serve ads**, so they return no metrics | Detection and demo run on manifest-described synthetic/public data; API path proves integration only ([data-sources](data/data-sources.md)) |
| **API access** | The Google Cloud project starts with **Test access** (test accounts only, 15,000 operations/day) | Plenty for daily reporting; production data would need Explorer access and an account owner's permission |
| **Budget** | Student budget; aim for near-zero monthly cost | Cloud Run scale-to-zero; jobs once a day; database hosting choice is an open decision ([decision-log](planning/decision-log.md)) |
| **Time** | Built alongside coursework; roughly 10–15 hours a week assumed | Milestones sized for 10 weeks ([development-plan](planning/development-plan.md)) |
| **Team** | Solo developer | Strong automation (CI, tests, docs) to catch mistakes a reviewer would catch |
| **Hardware** | Local development on a laptop with 8 GB RAM | Lean local stack: Postgres, API and Angular dev server only; no heavy local services |
| **Stack** | Angular + TypeScript, FastAPI, PostgreSQL, Docker, GitHub Actions, Cloud Run (fixed to match the target job posting) | Decisions inside this stack are recorded in the decision log |

---

## 5. Assumptions

| ID | Assumption | If wrong |
| --- | --- | --- |
| AS-1 | A Google Cloud project with the Google Ads API enabled and a test manager account can be set up within a week | Build the CSV source first (already planned); mock the API in tests |
| AS-2 | Synthetic data with weekly patterns and noise is realistic enough to tune thresholds | Add a public dataset as a second evaluation set |
| AS-3 | Campaign-level daily data is available by early morning in the account's time zone | Schedule is configurable; lookback re-ingest corrects late data |
| AS-4 | One user per deployment is enough for v1 | Data model already supports many users per account |
| AS-5 | A transactional email provider's free tier (or SMTP) is enough for demo alert volume | In-app notifications remain the primary channel |

---

## 6. Dependencies

| Dependency | Used for | Risk link |
| --- | --- | --- |
| Google Ads API + `google-ads` Python client library | Live ingestion path | R1, R2, R11, R12 in [risk-register](planning/risk-register.md) |
| Google Cloud (Cloud Run, Cloud Run Jobs, Cloud Scheduler, Secret Manager, Artifact Registry) | Hosting and scheduling | R9 |
| PostgreSQL (managed, provider to be chosen) | Storage | R15 |
| Email provider / SMTP | Alert email | R8 |
| GitHub + GitHub Actions | Source control, CI/CD | — |

---

## 7. MVP vs. full v1

To keep a working product early, v1 is built in two slices.

| Slice | Contents | Done when |
| --- | --- | --- |
| **MVP (end of milestone M4)** | CSV source → Postgres → z-score detection → in-app alerts → dashboard with alert list and one trend chart; runs locally in Docker | A planted spend spike appears as an in-app alert on the local dashboard |
| **Full v1 (end of milestone M8)** | Adds Google Ads API source, email, settings, MAD option, grouping, auth hardening, CI/CD, Cloud Run deployment, evaluation report | All P0 and P1 requirements pass their acceptance criteria |

---

## 8. Scope change process

1. Write the request as a backlog item in [backlog.md](planning/backlog.md) with its reason.
2. Check it against this document: is it in, out, or new?
3. If it is new and needed for v1, record the decision and its trade-off (time, risk) in the [decision-log](planning/decision-log.md), and move an item of similar size out of v1 if the timeline is fixed.
4. Update the PRD, requirements and this file together, in one PR, so the documents never disagree.

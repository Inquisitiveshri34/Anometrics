# Anometrics — Product Requirements Document (PRD)

> The single source of truth for **what** Anometrics v1 is, **who** it serves, **why** it matters, **how success is measured**, and **what must be true to release it**. Detailed requirements live in the linked documents; this PRD ties them together.

| Field | Value |
| --- | --- |
| Product | **Anometrics** — campaign performance dashboard with anomaly alerts |
| Document | `docs/requirements/PRD.md` |
| Version | 0.1 (draft) |
| Status | Draft for self-review before build |
| Author / owner | Diya Shrivastava |
| Last updated | 2026-12-17 |
| Related | [03-problem-statement](../03-problem-statement.md) · [04-project-scope](../04-project-scope.md) · [personas](personas.md) · [FR](functional-requirements.md) · [NFR](non-functional-requirements.md) · [user-stories](user-stories.md) · [acceptance-criteria](acceptance-criteria.md) |

---

## 1. Summary

Anometrics checks every ad campaign every day, compares each metric with that campaign's own recent normal, and tells the advertiser **the same day**, in **plain language**, when spend, traffic or conversions move far outside it. It shows the data in a clean dashboard with KPIs, trends and an alert history.

**One-sentence value proposition:** *Catch budget leaks and broken tracking the next morning, not next week, with alerts anyone can understand.*

## 2. Background and problem

Advertisers usually discover budget typos, bad bid changes, junk traffic and broken conversion tags days late, in weekly reviews, after the money is gone. The root causes are: no automatic sense of "normal" per campaign, too many campaigns to inspect by hand, fixed rules that break when budgets change, and technical alerts that non-specialists can't act on. Full analysis: [03-problem-statement](../03-problem-statement.md).

## 3. Objectives

| # | Objective | Measured by (see §8) |
| --- | --- | --- |
| O1 | **Detect fast:** surface a serious change on the next scheduled run | Detection delay |
| O2 | **Detect accurately:** catch planted anomalies without flooding users | Recall, precision, false alarms per campaign-month |
| O3 | **Explain clearly:** a non-technical reader knows what changed and what to check | Explanation check |
| O4 | **Ship like a professional product:** tested, secured, deployed, documented | Engineering metrics, release criteria |
| O5 | **Demonstrate target-role skills:** API integration, full-stack delivery, SQL, scheduled jobs, auth, testing, CI/CD, client communication | Portfolio deliverables |

## 4. Non-goals (v1)

- Changing anything in ad accounts (pausing, bidding, budgets).
- Ad-group/keyword-level analysis, hourly data, other ad platforms.
- ML forecasting or generative-AI explanations.
- Multi-tenant SaaS features (sign-up, billing, teams, roles).

Full list and reasons: [04-project-scope §3](../04-project-scope.md#3-out-of-scope-v1).

## 5. Users

| Persona | Role | Main job to be done |
| --- | --- | --- |
| **P1 Meera** (primary) | Small-business owner | "Tell me early when my ad money is being wasted." |
| **P2 Arjun** (primary) | Agency account manager | "Show me what needs attention today, worst first." |
| **P3 Sana** (secondary) | Analyst | "Show me why it was flagged and let me tune it." |
| **P4 Operator** (internal) | Runs the deployment | "Tell me jobs ran; let me fix data safely." |

Details: [personas](personas.md).

## 6. Key user journeys

### J1 — Meera gets a spend-spike alert (P1)
1. Overnight, a budget typo makes Campaign X spend 3.2× its normal.
2. Next morning, the scheduled ingest pulls yesterday's data; detection flags `cost` as critical.
3. Meera's phone shows the email: *"Spend is 3.2× the 14-day average for Campaign X (₹12,400 vs ₹3,880) on 16 Dec 2026."* with *"What to check: recent budget or bid changes, new keywords or audiences."*
4. She taps the link, sees the chart with the spike far above the shaded normal range, fixes the budget in her ad account, and marks the alert **acknowledged**.

### J2 — Arjun triages his morning (P2)
1. He opens Anometrics → **Alerts**, filter *All accounts · Open · sorted by severity*.
2. Three critical alerts on top: one zero-conversion alert (possible tracking problem), two spend spikes.
3. He opens each, checks the detail, contacts the client about the tag, acknowledges the alerts; mutes a campaign the client is intentionally scaling for a sale.

### J3 — Sana tunes sensitivity (P3)
1. She sees several weekend alerts she marked **false positive**.
2. In **Settings**, she switches the account to **MAD** with a 28-day window and threshold 3.5.
3. Next week's alert list is quieter; the evaluation report (for the demo dataset) shows how the change affects precision and recall.

### J4 — Operator recovers from a failed run (P4)
1. The dashboard shows a banner: *"Data may be out of date: last update failed at 06:32."*
2. The job status page shows `AUTH_FAILED`. The operator refreshes the OAuth token in Secret Manager.
3. Runs `anometrics backfill --account … --from … --to … --dry-run`, checks output, then runs it for real. The banner clears.

## 7. Features and requirements

### 7.1 Feature list

| # | Feature | Priority | Requirements | Stories |
| --- | --- | --- | --- | --- |
| F-A | **Data ingestion** from Google Ads API (test account) and manifest-described CSV datasets; daily schedule; lookback re-ingest; gap-filling; metadata sync; run log | P0 (CSV) / P1 (API) | FR-01 – FR-06, FR-17, FR-23 | US-04 – US-09, US-27 |
| F-B | **Anomaly detection**: rolling baseline (z-score, MAD), minimum volume, zero-conversion rule, severity, stored details | P0 | FR-07 – FR-09, FR-18 | US-10 – US-14 |
| F-C | **Alerts**: in-app and email, plain-language templates, grouping, status workflow, mute, unread count | P0 / P1 / P2 | FR-10, FR-11, FR-19, FR-21, FR-24 | US-15 – US-19 |
| F-D | **Dashboard**: KPI cards, trend chart with baseline band, alert history, alert detail | P0 | FR-12 – FR-14 | US-20 – US-23 |
| F-E | **Access**: login, sessions, account-level isolation | P1 | FR-15 | US-01 – US-03 |
| F-F | **Settings**: detection parameters, channels, recipients | P1 | FR-16 | US-13, US-24 |
| F-G | **Operations**: job status, re-run, backfill | P1 | FR-20, FR-22 | US-25, US-26 |
| F-H | **Evaluation toolkit**: synthetic generator, anomaly injector, evaluation command | P0 / P1 | FR-25, FR-26 | US-28, US-29 |

### 7.2 Screens (v1)

| Screen | Purpose | Main elements |
| --- | --- | --- |
| **Login** | Authenticate | Email, password, error message, lockout notice |
| **Overview (dashboard)** | Account health at a glance | Account switcher, date range, KPI cards, campaign table (spend, conversions, CPA, open alerts), mini trend, latest alerts, stale-data banner |
| **Campaign view** | One campaign over time | Metric selector, trend chart with baseline band and anomaly markers, table toggle |
| **Alerts** | Triage | Filters (account, campaign, metric, severity, status, dates), sort, paging, bulk acknowledge |
| **Alert detail** | Understand and act | Headline, what-to-check, anomaly breakdown (method, window, baseline, spread, z, ratio), chart, status actions with note, mute |
| **Settings** | Tune | Method, window, threshold, minimum history and volume, conversion lag, channels, recipients, change history |
| **Jobs** | Operate | Last 30 runs with status, duration, counts, errors |

Wireframes will be added to `docs/ui/wireframes/` during design.

### 7.3 Detection behaviour (product view)

| Situation | What the user sees |
| --- | --- |
| Spend 3× normal | **Critical** alert, headline with multiple and amounts |
| Conversions 0 with normal clicks (baseline ≥ 3/day) | **Critical** "possible tracking problem" alert next morning |
| CPC up sharply | **Warning** alert with "check bids and competition" hint |
| Conversions much higher than normal | **Info** in-app note only (good news is still worth knowing) |
| Tiny campaign fluctuating | Nothing (minimum-volume rule) |
| New campaign (< 7 days) | Nothing yet; campaign shows "learning normal range" |

Exact rules: [detection-method](../detection/detection-method.md). Exact wording: [alert-message-spec](../detection/alert-message-spec.md).

## 8. Success metrics

All targets are **provisional** and will be confirmed after the first evaluation run. Evaluation (PR-25, commit `ec87980`, new defaults): see the [evaluation report](../evaluation/evaluation-report.md).

### 8.1 Detection quality (measured on labelled datasets)

| Metric | Definition | Target |
| --- | --- | --- |
| **Recall — major anomalies** | Planted spikes ≥ 3× and zero-conversion events that are flagged | 100% — **not met** (86% / 100% / 67% / 100% on the four sets; [report §6](../evaluation/evaluation-report.md#6-targets-prd-81)) |
| **Recall — all planted anomalies** | Includes smaller (2×) and gradual ones | Measure and report; aim ≥ 80% — met on 3 of 4 sets (87%, 100%, 75%, 100%) |
| **Precision** | Flags that match a planted anomaly ÷ all flags | Measure and report; aim ≥ 70% on `synthetic_v1` — **not met** (36.4%; see [report §7](../evaluation/evaluation-report.md#7-why-precision-is-still-below-70-and-the-trade-off-we-accepted)) |
| **False alarms** | Unmatched alerts per campaign per 30 days | ≤ 1 at default settings — met on 3 of 4 sets (0.77, 0.30, 0.71; 1.07 on `synthetic_shift_v1`) |
| **Detection delay** | Days from anomaly date to first alert | Median 0–1 (0 = alerted the morning after) for volume metrics and zero-conversion — **met** (1) |

### 8.2 Explainability

| Metric | Target |
| --- | --- |
| Alerts passing template completeness check | 100% |
| Non-technical reviewer can state what changed and what to check | ≥ 9 of 10 sampled alerts |

### 8.3 Engineering

| Metric | Target |
| --- | --- |
| CI on `main` | Green; lint, types, tests, coverage gates enforced |
| Coverage | ≥ 90% detection & templates; ≥ 75% backend overall |
| Dashboard API p95 latency | ≤ 800 ms on demo data |
| Local start | ≤ 3 commands from fresh clone |
| Monthly cloud cost | Near zero; budget alert configured |

### 8.4 Portfolio

| Deliverable | Done when |
| --- | --- |
| Public repo with README, docs, diagrams | Pinned on GitHub |
| Live demo on Cloud Run with synthetic data | URL in README |
| 2–3 minute demo video | Linked from README |
| Evaluation report | Published in `docs/evaluation/` |

## 9. Release criteria (v1)

v1 is released when **all** are true:

- [x] 1. All **P0** and **P1** functional requirements pass their acceptance criteria. Evidence: [traceability matrix](traceability-matrix.md); 21 backend acceptance files and the E2E specs pass ([release test report](../testing/release-test-report.md) §1).
- [ ] 2. All **P0** and **P1** non-functional requirements meet their targets or have a recorded, accepted exception in the decision log. Evidence: [release test report](../testing/release-test-report.md) §2. **Open:** NFR-14 on WebKit (two locked tests fail on macOS only, §3) and the deployed load test.
- [x] 3. The evaluation report is written from real runs, and default settings are chosen from it. Evidence: [evaluation report](../evaluation/evaluation-report.md), decisions D24 to D26. The precision target was not met; this is recorded there.
- [x] 4. No open critical or high security findings. Evidence: `pip-audit` clean, `npm audit --audit-level=high` clean, `test_pr26_security.py`.
- [ ] 5. Deployment on Cloud Run works end to end: scheduled ingest → detect → in-app + email alert → dashboard. **Open:** needs the owner's cloud deploy ([deployment guide](../deployment/deployment-guide.md)); record the result in the release test report.
- [x] 6. README, setup, deployment and runbook docs are complete enough for someone else to run the project. Evidence: [README](../../README.md), [local setup](../deployment/local-setup.md), [troubleshooting](../operations/troubleshooting.md), [runbook](../operations/runbook.md). A fresh-clone check on another machine is a manual item.

## 10. Assumptions, constraints and dependencies

Summarised from [04-project-scope](../04-project-scope.md):

- **Constraint:** Google Ads test accounts have no metrics → detection is demonstrated on manifest-described datasets; the API path proves integration.
- **Constraint:** solo developer, student budget, ~10–15 hours/week.
- **Dependency:** Google Cloud project with the Google Ads API enabled (Test access), OAuth client, test manager and client accounts.
- **Dependency:** managed PostgreSQL and an email provider (both open decisions).

## 11. Risks (top 5)

| Risk | Mitigation |
| --- | --- |
| Test accounts return no metrics (R1) | Dataset path is first-class; API path tested with mocks + one real call |
| Late conversions cause false drops (R3) | Lookback re-ingest; conversion lag; zero-conversion rule needs normal clicks |
| Weekly seasonality causes false alarms (R4) | Measure in evaluation; same-weekday baseline in v1.1 if needed |
| OAuth refresh token expires during testing (R11) | Runbook steps; `AUTH_FAILED` handling; stale-data banner |
| Scope creep (R10) | Fixed v1 scope; changes go through the decision log |

Full register: [risk-register](../planning/risk-register.md).

## 12. Release plan (summary)

| Milestone | Outcome |
| --- | --- |
| M0 | Repo, docs, CI skeleton |
| M1 | Database schema + dataset ingest |
| M2 | Detection engine + synthetic generator |
| M3 | API (read endpoints) |
| M4 | **MVP**: Angular dashboard + in-app alerts, local Docker |
| M5 | Auth, settings, alert workflow, grouping, email |
| M6 | Google Ads API source |
| M7 | Cloud Run deployment, scheduler, CI/CD |
| M8 | Evaluation, hardening, docs, demo video → **v1** |

Details: [development-plan](../planning/development-plan.md).

## 13. Open questions

| # | Question | Owner | Decide by |
| --- | --- | --- | --- |
| Q1 | Which managed PostgreSQL host (Cloud SQL vs an external free tier)? | Diya | M7 (OD1) |
| Q2 | Which email provider (transactional API vs SMTP)? | Diya | M5 (OD2) |
| Q3 | Which chart library for Angular? | Diya | M4 (OD3) |
| Q4 | Is a public ads dataset with daily campaign data and a usable licence available as a second evaluation set? | Diya | M2 (OD5) |
| Q5 | Should v1.1 add a same-weekday baseline? | Decided by evaluation results | M8 |

## 14. Change log

| Version | Date | Change |
| --- | --- | --- |
| 0.1 | 2026-12-17 | First draft |

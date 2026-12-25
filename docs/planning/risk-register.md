# Anometrics — Risk Register

> Everything that could stop Anometrics from meeting its goals, scored by likelihood and impact, with early-warning triggers, mitigations (reduce the chance), contingencies (what to do if it happens anyway), owners and review dates.

| Field | Value |
| --- | --- |
| Document | `docs/planning/risk-register.md` |
| Version | 1.0 (release statuses; supersedes the risk table in `02-project-description.md` §8) |
| Author / owner of all risks | Diya Shrivastava |
| Last updated | 2026-12-21 |
| Review cadence | Weekly (5 minutes in the end-of-week routine) and at every milestone exit |
| Related | [development-plan](development-plan.md) · [decision-log](decision-log.md) · [04-project-scope](../04-project-scope.md) |

---

## 1. Scoring

**Likelihood (L)** and **Impact (I)** are scored 1–5. **Score = L × I.**

| Score | Level | Response |
| --- | --- | --- |
| 15–25 | **High** | Active mitigation now; reviewed weekly |
| 8–14 | **Medium** | Mitigation planned in a named PR; reviewed weekly |
| 1–7 | **Low** | Monitor at milestone reviews |

| L | Meaning | I | Meaning |
| --- | --- | --- | --- |
| 1 | Very unlikely | 1 | Barely noticeable |
| 2 | Unlikely | 2 | Small rework (< 1 day) |
| 3 | Possible | 3 | Noticeable delay or quality loss (days) |
| 4 | Likely | 4 | Milestone slips or a key feature is weakened |
| 5 | Almost certain | 5 | Project goal fails or serious harm (e.g. leaked secret) |

Scores below are **after** planned mitigations are in place ("residual"), with the inherent score shown for comparison.

## 2. Risk heat map (residual)

| Impact ↓ / Likelihood → | 1 | 2 | 3 | 4 | 5 |
| --- | --- | --- | --- | --- | --- |
| **5** | | R7 | | | |
| **4** | | | R10, R13 | R16 | |
| **3** | | R9, R15 | R2, R4, R6, R11, R12, R17, R19 | R3, R14 | R1 |
| **2** | | | R8, R18 | R5 | |
| **1** | | | | | |

---

## 3. Register

### Product and data risks

| ID | Risk | Category | Inherent (L×I) | Residual (L×I) | Trigger / early warning | Mitigation | Contingency | Status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **R1** | Google Ads **test accounts return no metrics**, so detection can't be shown on API data | Data | 5×4 = 20 | 5×3 = **15** | Confirmed by Google forum answers (fact, not a guess) | Dataset path is first-class (D12, D22); API path proves integration; fixtures with metric rows test the adapter | Optional production account with written permission and Explorer access | **Accepted, mitigated** |
| **R3** | **Late conversions** make recent days look like drops | Detection | 4×4 = 16 | 4×3 = **12** | Conversion-drop alerts retracted next day; synthetic replay shows drops on recent days | Lookback re-ingest (D5); conversion lag (D15); zero-conversion rule requires normal clicks | Increase lag to 3; raise `zero_conv_min_baseline` | Accepted for v1: conversion lag 2 days; the zero-conversion retraction bug was fixed (PR-25) |
| **R4** | **Weekly seasonality** (weekend dips) triggers false alarms | Detection | 4×3 = 12 | 3×3 = **9** | Many alerts on Sat/Sun in `synthetic_seasonal_v1`; user false-positive marks cluster on weekends | Measure in evaluation; MAD option; volume rules | Add same-weekday baseline (AN-900) in v1.1 or pull into v1 if the evaluation demands it | Accepted for v1: measured in PR-25; same-weekday baseline deferred to v1.1 (D25) |
| **R5** | **Small campaigns** produce noisy ratios | Detection | 4×3 = 12 | 4×2 = **8** | Alerts on campaigns with < 30 clicks/day | Minimum-volume rules (D4); `synthetic_small_v1` | Raise thresholds; hide ratio checks for small campaigns entirely | Accepted for v1: `synthetic_small_v1` precision 20%; documented in the evaluation report |
| **R6** | **Alert floods** when metrics move together or on persistent changes | Product | 4×3 = 12 | 3×3 = **9** | > 3 alerts/day for one campaign in replay; repeated alerts after a level shift | Grouping (D9); exclusion cap; mute (FR-21); severity-increase-only re-notify | Daily digest email option | Open |
| **R14** | **Synthetic data is too easy**, making evaluation look better than reality | Evaluation | 4×3 = 12 | 4×3 = **12** | Near-perfect scores on `synthetic_v1` | Multiple synthetic sets with seasonality, small volumes, shifts, gradual drift; public dataset if available (OD5); report limitations honestly | State clearly in the report and README that results are on synthetic data | Accepted: stated in the evaluation report (3 to 15 anomalies per set) and the README |
| **R19** | **False critical alerts from conversion-ratio metrics** (`cpa`, `cvr`) when conversions are low: ordinary count noise gives a large z-score and a critical severity | Detection | 4×3 = 12 | 3×3 = **9** | Critical `cpa`/`cvr` alerts on campaigns with no planted anomaly in replay (3 of 8 critical alerts on `synthetic_mini`); user false-positive marks on CPA alerts | Alerts are grouped (D9); minimum-volume rules (D4); decision OD6 to be settled with per-metric precision from the PR-25 evaluation | Mitigated: `cpa`/`cvr` are evidence only (D26); remaining gap is a conversion-efficiency drop with normal volumes | Mitigated (D26) |

### Technical risks

| ID | Risk | Category | Inherent | Residual | Trigger | Mitigation | Contingency | Status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **R2** | **Google Cloud / Google Ads API setup delays** (OAuth, test manager account, access level) | Integration | 3×4 = 12 | 3×3 = **9** | AN-008 not done by end of week 2 | Start setup in week 1 in parallel; CSV path first; adapter tested with fakes | Ship v1 with fixture-tested adapter + documented manual steps (development-plan §9) | Open |
| **R11** | **OAuth refresh token expires** (consent screen in *Testing* status) and scheduled runs fail | Integration | 4×3 = 12 | 3×3 = **9** | `AUTH_FAILED` in `job_runs`; stale-data banner | Runbook step; clear error code; banner + log alert; consider *In production* status after checking Google's policy | Regenerate token; demo runs on `demo_live` dataset regardless | Open |
| **R12** | **Google Ads API changes**: version sunset, access-model changes (as happened with the 2026 developer-token sunset) | Integration | 3×3 = 9 | 3×3 = **9** | Release notes / sunset dates; deprecation warnings in logs | Pin version + library (NFR-15); only long-standing fields; monthly release-note check | Bump version in a dedicated PR; fall back to dataset demo while fixing | Open |
| **R13** | **Time-zone and date bugs** (wrong "yesterday", UTC vs account day) | Correctness | 4×4 = 16 | 3×4 = **12** | Off-by-one dates in tests; anomalies on the wrong day | `metric_date` always account-local (architecture §8.4); dedicated tests for time zones east and west of UTC and DST zones | Backfill and re-score after the fix (FR-22) | Open |
| **R15** | **Database hosting cost or free-tier limits** | Cost | 3×3 = 9 | 2×3 = **6** | Billing estimate above budget; connection limits hit | Cost check before M7 (OD1); tiny data volume; scale-to-zero compute | Run the public demo on a small external managed Postgres; keep Cloud SQL notes for the write-up | Open |
| **R18** | **Cold starts** make the demo feel slow | UX | 3×2 = 6 | 3×2 = **6** | First request > 5 s after idle | Small images, lazy routes, warm-up request in the demo script | Set min instances = 1 only during interviews/demos | Open |

### Security and privacy risks

| ID | Risk | Category | Inherent | Residual | Trigger | Mitigation | Contingency | Status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **R7** | **Secrets leaked** (refresh token, DB password, JWT key) in the repo, logs or screenshots | Security | 3×5 = 15 | 2×5 = **10** | Secret-scanning alert; token visible in a log | Push protection + secret scanning; Secret Manager; WIF (no JSON keys); log redaction tests; PR checklist | Revoke OAuth grant, rotate all secrets, purge history if needed, note in CHANGELOG | Open |
| — | Cross-account data exposure | Security | 3×4 = 12 | 1×4 = 4 | Cross-account test failure | Scope dependency on all routes; generated cross-account suite (NFR-04) | Hotfix + review all repository methods | Monitor |
| — | Use of real client data without permission | Ethics | 2×5 = 10 | 1×5 = 5 | Any production account considered | Written permission rule (data-sources §6, DH-6) | Remove data, revoke access | Monitor |

### Project risks

| ID | Risk | Category | Inherent | Residual | Trigger | Mitigation | Contingency | Status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **R10** | **Scope creep** (ML models, more platforms, extra features) | Scope | 4×4 = 16 | 3×4 = **12** | New items appear in a milestone without a decision entry | Fixed v1 scope (04-project-scope); scope change process; parking lot | Move P2 items to v1.1 | Closed at v1: scope held; v1.1 items listed in the README roadmap |
| **R16** | **Time conflicts** with coursework, exams, applications | Schedule | 5×4 = 20 | 4×4 = **16** | Two weeks in a row under 8 hours | Half-weeks planned for exams; buffer week; small PRs that leave `main` working | Fallback plan (development-plan §9) | Open |
| **R17** | **Angular learning curve** slows the frontend | Skills | 3×3 = 9 | 3×3 = **9** | PR-13/14 take more than twice their estimate | Start with the official tutorial-sized shell; signals and standalone components only; generated API client | Simplify UI (fewer screens, plain tables), keep the chart | Open |
| **R8** | **Email deliverability** (spam folder, provider limits) | Ops | 3×2 = 6 | 3×2 = **6** | Test emails land in spam; send failures | In-app is the primary channel; transactional provider or SMTP chosen in OD2; delivery status shown | Use in-app only for the demo; show mailpit captures | Open |
| **R9** | **Cloud costs** surprise | Cost | 2×3 = 6 | 2×3 = **6** | Budget alert email | Scale to zero; daily job; budget alert set before first deploy | Shut down services; keep local demo | Open |

---

## 4. Top risks this week

| Rank | Risk | Score | Next action | Due |
| --- | --- | --- | --- | --- |
| 1 | R16 Time conflicts | 16 | Mark exam weeks as half weeks in the tracker | Week 1 |
| 2 | R1 No metrics on test accounts | 15 | Build dataset path first (PR-05/06) | M1 |
| 3 | R3 Late conversions | 12 | Include lag profile in the generator (AN-021) | M2 |
| 4 | R13 Time-zone bugs | 12 | Write time-zone test cases before ingest code (AN-018) | M1 |
| 5 | R10 Scope creep | 12 | Keep parking lot updated; no new FR without a decision | Ongoing |

## 5. Closed / retired risks

| ID | Risk | Closed on | Why |
| --- | --- | --- | --- |
| — | Developer token needed for API calls | 2026-12-17 | Google sunset developer tokens on 9 Sep 2026; access now via the Cloud project (D14) |

## 6. Change log

| Date | Change |
| --- | --- |
| 2026-12-17 | Register created from `02-project-description.md` §8; added R11–R18; scored all risks |
| 2026-12-19 | Added R19 (false critical alerts from conversion-ratio metrics; see decision OD6) |

# Anometrics — User Stories

> The product described from the user's side, grouped into epics. Each story follows **"As a [persona], I want [capability], so that [benefit]"**, links to its functional requirements, and has acceptance criteria in [acceptance-criteria.md](acceptance-criteria.md) under the same number (US-10 → AC-10.x).

| Field | Value |
| --- | --- |
| Document | `docs/requirements/user-stories.md` |
| Version | 0.1 (draft) |
| Author | Diya Shrivastava |
| Last updated | 2026-12-17 |
| Related | [personas](personas.md) · [functional-requirements](functional-requirements.md) · [backlog](../planning/backlog.md) |

---

## 1. Conventions

- **Personas:** P1 Meera (small-business owner), P2 Arjun (agency account manager), P3 Sana (analyst), P4 Operator. See [personas](personas.md).
- **Priority:** P0 (MVP), P1 (v1), P2 (nice to have) — same scale as the requirements.
- **Estimate:** story points on a 1, 2, 3, 5, 8 scale (relative effort for one developer; 1 ≈ a couple of hours, 8 ≈ several days).
- **INVEST check:** each story is meant to be Independent, Negotiable, Valuable, Estimable, Small and Testable. Stories of 8 points are candidates for splitting during planning.

## 2. Epic map

| Epic | Goal | Stories | Points |
| --- | --- | --- | --- |
| **E1 Access** | Only the right people see an account's data | US-01 – US-03 | 8 |
| **E2 Ingestion** | Correct, complete daily data arrives without manual work | US-04 – US-09, US-27 | 31 |
| **E3 Detection** | Unusual days are found reliably and explainably | US-10 – US-14 | 23 |
| **E4 Alerts** | The right person hears about it, clearly, once | US-15 – US-19 | 18 |
| **E5 Dashboard** | Numbers, trends and history are easy to read | US-20 – US-23 | 21 |
| **E6 Settings** | Sensitivity and channels can be tuned | US-24 (+ US-13) | 3 |
| **E7 Operations** | Jobs can be watched and repaired safely | US-25, US-26 | 8 |
| **E8 Evaluation** | The detector's quality is measured, not assumed | US-28, US-29 | 13 |
| **Total** | | **29 stories** | **125** |

## 3. User story map (journey view)

```
Set up            →  Data arrives         →  Problems found        →  User told            →  User acts / reviews
---------------------------------------------------------------------------------------------------------------------
US-01 log in         US-05 daily pull         US-10 spend spike        US-15 email alert       US-17 acknowledge
US-04 connect API    US-06 load dataset       US-11 zero conversions   US-16 grouped alert     US-22 alert history
US-24 channels       US-07 late conv. fixed   US-12 ignore tiny        US-19 unread count      US-21 trend chart
US-13 sensitivity    US-08 zero days filled   US-14 numbers stored                             US-23 alert detail
                     US-27 names/status sync                                                    US-18 mute campaign
                     US-09 run log                                                              US-20 KPI cards
                                                                                                US-25 job status
                                                                                                US-26 re-run/backfill
```

---

## 4. Stories

### E1 — Access

| ID | Story | Persona | Priority | Pts | FRs |
| --- | --- | --- | --- | --- | --- |
| **US-01** | As a **user**, I want to **log in with my email and password**, so that **only I can see my ad accounts' data**. | P1, P2, P3 | P1 | 3 | FR-15 |
| **US-02** | As an **agency account manager**, I want to **see all accounts I'm linked to and switch between them or view them together**, so that **I can monitor my whole portfolio from one place**. | P2 | P1 | 3 | FR-15, FR-14 |
| **US-03** | As a **user**, I want **my session to expire and to be able to log out**, so that **my data stays safe on a shared computer**. | P1, P2 | P1 | 2 | FR-15 |

### E2 — Ingestion

| ID | Story | Persona | Priority | Pts | FRs |
| --- | --- | --- | --- | --- | --- |
| **US-04** | As an **operator**, I want to **connect a Google Ads (test) account through OAuth2**, so that **the app can read campaign data without me exporting files**. | P4 | P1 | 5 | FR-01 |
| **US-05** | As an **operator**, I want **campaign metrics to be pulled automatically every morning**, so that **detection always has yesterday's data without me doing anything**. | P4 | P1 | 8 | FR-02, FR-03, FR-05 |
| **US-06** | As an **operator**, I want to **load a CSV dataset described by a manifest**, so that **I can demo and test the system with realistic data even though test accounts have no traffic**. | P4 | P0 | 5 | FR-04 |
| **US-07** | As an **analyst**, I want **the last few days to be re-fetched on every run**, so that **late-arriving conversions correct earlier numbers instead of looking like drops**. | P3 | P0 | 3 | FR-05 |
| **US-08** | As an **analyst**, I want **days with no activity on an active campaign stored as zeros**, so that **a campaign that stops completely is flagged instead of silently missing**. | P3 | P0 | 3 | FR-17 |
| **US-09** | As an **operator**, I want **every job run recorded with its counts, duration and errors**, so that **I can tell whether last night's data is complete**. | P4 | P0 | 2 | FR-06, FR-20 |
| **US-27** | As an **account manager**, I want **campaign names and statuses to stay in sync with the ad account**, so that **alerts use the names I recognise and paused campaigns don't trigger alerts**. | P2 | P1 | 5 | FR-23 |

### E3 — Detection

| ID | Story | Persona | Priority | Pts | FRs |
| --- | --- | --- | --- | --- | --- |
| **US-10** | As a **small-business owner**, I want **a campaign's spend, clicks and costs compared with its own recent normal**, so that **a sudden spike is caught even if the number looks fine for another campaign**. | P1 | P0 | 8 | FR-07, FR-08 |
| **US-11** | As a **small-business owner**, I want **to be warned when a campaign that usually gets conversions suddenly gets none while clicks continue**, so that **I can fix a broken tag or checkout before more money is wasted**. | P1 | P0 | 5 | FR-18 |
| **US-12** | As an **analyst**, I want **campaigns with very small numbers excluded from ratio checks**, so that **I'm not alerted about noise like 1 conversion vs 3**. | P3 | P0 | 3 | FR-08 |
| **US-13** | As an **analyst**, I want to **choose the method, baseline window and threshold per account**, so that **I can balance sensitivity and false alarms for each business**. | P3 | P1 | 5 | FR-16 |
| **US-14** | As an **analyst**, I want **every anomaly saved with the exact numbers behind it**, so that **I can explain and audit any alert later**. | P3 | P0 | 2 | FR-09 |

### E4 — Alerts

| ID | Story | Persona | Priority | Pts | FRs |
| --- | --- | --- | --- | --- | --- |
| **US-15** | As a **small-business owner**, I want **an email in plain language telling me what changed, by how much, and what to check**, so that **I can act within minutes without opening a dashboard**. | P1 | P0 (in-app) / P1 (email) | 5 | FR-10 |
| **US-16** | As an **agency account manager**, I want **one alert per campaign per day even when several metrics move together**, so that **my inbox isn't flooded by one incident**. | P2 | P1 | 5 | FR-19 |
| **US-17** | As an **agency account manager**, I want to **mark alerts as acknowledged, dismissed or false positive**, so that **I know what's handled and the system learns which alerts were wrong**. | P2 | P1 | 3 | FR-11 |
| **US-18** | As an **agency account manager**, I want to **mute a campaign for a few days**, so that **planned changes (e.g. a sale launch) don't trigger alerts**. | P2 | P2 | 3 | FR-21 |
| **US-19** | As a **user**, I want to **see how many unread alerts I have**, so that **I know at a glance whether anything needs attention**. | P1, P2 | P2 | 2 | FR-24 |

### E5 — Dashboard

| ID | Story | Persona | Priority | Pts | FRs |
| --- | --- | --- | --- | --- | --- |
| **US-20** | As a **small-business owner**, I want **headline numbers (spend, clicks, conversions, CPA) with change vs the previous period**, so that **I understand performance in seconds**. | P1 | P0 | 5 | FR-12 |
| **US-21** | As an **analyst**, I want **a trend chart per campaign and metric with the normal range shaded and anomaly days marked**, so that **I can see how unusual a day really was**. | P3 | P0 | 8 | FR-13 |
| **US-22** | As an **agency account manager**, I want **a filterable, sortable list of alerts across my accounts**, so that **I can work through the worst ones first**. | P2 | P0 | 5 | FR-14 |
| **US-23** | As an **analyst**, I want **an alert detail page showing method, window, baseline, spread, z-score and the chart**, so that **I can verify the alert myself**. | P3 | P0 | 3 | FR-09, FR-13 |

### E6 — Settings

| ID | Story | Persona | Priority | Pts | FRs |
| --- | --- | --- | --- | --- | --- |
| **US-24** | As a **user**, I want to **choose whether alerts come by email, in-app or both, and who receives the email**, so that **alerts reach the right people**. | P1, P2 | P1 | 3 | FR-16 |

### E7 — Operations

| ID | Story | Persona | Priority | Pts | FRs |
| --- | --- | --- | --- | --- | --- |
| **US-25** | As an **operator**, I want **a job status page and a warning banner when the last run failed or didn't happen**, so that **stale data never goes unnoticed**. | P4 | P1 | 3 | FR-20 |
| **US-26** | As an **operator**, I want to **re-run ingest or detection for a date range, with a dry-run option**, so that **I can repair data after a failure or a bug fix without creating duplicates**. | P4 | P1 | 5 | FR-22 |

### E8 — Evaluation

| ID | Story | Persona | Priority | Pts | FRs |
| --- | --- | --- | --- | --- | --- |
| **US-28** | As the **developer**, I want to **generate synthetic campaign data with planted anomalies from a manifest**, so that **I have ground truth to test the detector against**. | P4 | P0 | 5 | FR-25 |
| **US-29** | As the **developer**, I want **one command that replays a labelled dataset and reports precision, recall and detection delay for several settings**, so that **default settings are chosen from evidence**. | P4 | P1 | 8 | FR-26 |

---

## 5. Story → requirement coverage check

Every functional requirement is served by at least one story:

| FR | Stories | FR | Stories |
| --- | --- | --- | --- |
| FR-01 | US-04 | FR-14 | US-02, US-22 |
| FR-02 | US-05 | FR-15 | US-01, US-02, US-03 |
| FR-03 | US-05 | FR-16 | US-13, US-24 |
| FR-04 | US-06 | FR-17 | US-08 |
| FR-05 | US-05, US-07 | FR-18 | US-11 |
| FR-06 | US-09 | FR-19 | US-16 |
| FR-07 | US-10 | FR-20 | US-09, US-25 |
| FR-08 | US-10, US-12 | FR-21 | US-18 |
| FR-09 | US-14, US-23 | FR-22 | US-26 |
| FR-10 | US-15 | FR-23 | US-27 |
| FR-11 | US-17 | FR-24 | US-19 |
| FR-12 | US-20 | FR-25 | US-28 |
| FR-13 | US-21, US-23 | FR-26 | US-29 |

## 6. Stories deliberately not written for v1

| Idea | Reason it is out | Reference |
| --- | --- | --- |
| "Pause the campaign for me when spend spikes" | v1 is read-only | [04-project-scope §3](../04-project-scope.md#3-out-of-scope-v1) |
| "Tell me *why* spend spiked" | Needs change-history data | Scope, v2 |
| "Alert me on Slack / WhatsApp" | Email + in-app first | Scope, v1.1 |
| "Monitor my Meta ads too" | One platform in v1 | Scope, v2 |

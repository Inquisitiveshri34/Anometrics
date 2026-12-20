# Anometrics — Personas

> The people Anometrics is built for. Personas are **fictional composites** based on the failure modes in the [problem statement](../03-problem-statement.md); they are design tools, not research findings. Each persona lists goals, frustrations, technical comfort, and what they need from each part of the product, so design choices can be checked against a real-feeling person.

| Field | Value |
| --- | --- |
| Document | `docs/requirements/personas.md` |
| Version | 0.1 (draft) |
| Author | Diya Shrivastava |
| Last updated | 2026-12-17 |
| Related | [PRD](PRD.md) · [user-stories](user-stories.md) |

---

## Summary

| ID | Persona | Role | Priority | One-line need |
| --- | --- | --- | --- | --- |
| **P1** | Meera | Small-business owner running her own ads | **Primary** | "Tell me the same day if my ad money is being wasted, in words I understand." |
| **P2** | Arjun | Agency account manager | **Primary** | "Show me which of my many campaigns need attention today, worst first." |
| **P3** | Sana | Performance-marketing analyst | Secondary | "Let me see why something was flagged and tune it so I trust the alerts." |
| **P4** | Operator (the developer) | Runs and maintains the deployment | Internal | "Let me see if jobs ran, re-run them safely, and fix data without breaking anything." |

---

## P1 — Meera, small-business owner

| Attribute | Detail |
| --- | --- |
| **Background** | Runs an online home-décor store. Manages her own Google Ads with 4 campaigns. Spends a meaningful part of her marketing budget on ads. |
| **Technical comfort** | Comfortable with phones, email and spreadsheets. Knows "clicks" and "spend"; unsure about "CTR", "CPA" or "z-score". |
| **How she checks ads today** | Opens the ad platform once or twice a week, usually on weekends. Looks at total spend and orders. |
| **Goals** | Avoid wasting money. Know quickly when something breaks. Spend minutes, not hours, on ads. |
| **Frustrations** | Once found out a week late that conversion tracking had stopped after a website update. Dashboards show numbers but not whether they are *bad*. Alerts from other tools are full of jargon. |
| **Device and context** | Reads email on her phone first thing in the morning. |
| **What success looks like** | Gets one clear email when something is wrong, knows what to check, and otherwise hears nothing. |

**What Meera needs from each part of Anometrics**

| Area | Need | Design response |
| --- | --- | --- |
| Alerts | Plain language, money in her currency, one clear next step | [alert-message-spec](../detection/alert-message-spec.md): headline without jargon, "what to check" line |
| Volume | Few alerts; no spam on normal weekends | Minimum-volume rule, MAD option, seasonality check in evaluation |
| Dashboard | Big numbers first, trend second | KPI cards at the top; chart below |
| Setup | Little or nothing to configure | Sensible defaults (14-day window, threshold 3.5) |
| Email | Readable on a phone | Short subject; key sentence in the first line |

---

## P2 — Arjun, agency account manager

| Attribute | Detail |
| --- | --- |
| **Background** | Works at a small digital agency. Manages about 20 client accounts with 150+ campaigns in total. |
| **Technical comfort** | High for ad platforms; knows all the metrics; not a programmer. |
| **How he checks ads today** | Scans a few big accounts daily, others weekly; relies on client complaints for the rest. |
| **Goals** | Catch issues before the client does. Prioritise his day. Show clients he is on top of their spend. |
| **Frustrations** | Too many accounts to look at. Fixed rules need constant re-tuning when budgets change. Duplicate alerts when several metrics move at once. |
| **Device and context** | Desktop at work, many browser tabs; checks phone between meetings. |
| **What success looks like** | Opens Anometrics, sees a sorted list of today's critical alerts across all accounts, acknowledges them as he works. |

**What Arjun needs**

| Area | Need | Design response |
| --- | --- | --- |
| Alert list | Sorted by severity across accounts; filters | Alert history with filters and severity sort (FR-14) |
| Grouping | One alert per campaign-day, not five | Grouping rule (FR-19) |
| Workflow | Mark alerts as handled | Acknowledge / dismiss / false-positive states (FR-11) |
| Context | Size of change and baseline in one glance | Alert detail with observed vs baseline and chart |
| Noise control | Mute a campaign he knows is being changed | Campaign mute (FR-21) |

---

## P3 — Sana, performance-marketing analyst

| Attribute | Detail |
| --- | --- |
| **Background** | In-house analyst at a mid-size e-commerce company. Comfortable with SQL and statistics. |
| **Technical comfort** | High; wants to see the method. |
| **How she checks ads today** | Daily dashboards in a BI tool; ad-hoc SQL. |
| **Goals** | Trust the alerts. Understand exactly why something was flagged. Tune sensitivity. |
| **Frustrations** | "Black-box" anomaly tools she can't explain to her manager. |
| **What success looks like** | Can open any alert, see the baseline window, mean/median, spread, z-score and method, and adjust settings. |

**What Sana needs**

| Area | Need | Design response |
| --- | --- | --- |
| Transparency | Exact numbers behind each alert | Alert detail shows method, window, baseline, spread, z-score |
| Control | Change window, threshold, method per account | Settings (FR-16) |
| Feedback | Record false positives | False-positive status feeds evaluation (FR-11) |
| Chart | Baseline band and anomaly markers | Trend chart (FR-13) |

---

## P4 — Operator (the developer)

| Attribute | Detail |
| --- | --- |
| **Role** | Deploys and maintains Anometrics (in this project, Diya). |
| **Goals** | Know whether last night's jobs succeeded. Re-run or backfill without creating duplicates. Rotate secrets safely. |
| **Needs** | Job run status page (FR-20), manual re-run and backfill (FR-22), structured logs (NFR-09), idempotent jobs (NFR-02), a runbook. |

---

## Anti-personas (who Anometrics v1 is **not** for)

| Anti-persona | Why not |
| --- | --- |
| Large enterprises with data teams and existing monitoring | They need multi-platform, hourly data and SSO; out of scope |
| Users who want the tool to fix problems automatically | v1 is read-only by design |
| Advertisers on platforms other than Google Ads (live) | Only the Google Ads API and CSV datasets are supported in v1 |

---

## Persona → feature matrix

| Feature | P1 Meera | P2 Arjun | P3 Sana | P4 Operator |
| --- | :---: | :---: | :---: | :---: |
| Plain-language email alerts | ●●● | ●● | ● | — |
| In-app alert list with filters | ● | ●●● | ●● | — |
| Alert grouping | ●● | ●●● | ● | — |
| KPI cards | ●●● | ●● | ● | — |
| Trend chart with baseline band | ● | ●● | ●●● | — |
| Detection settings | — | ● | ●●● | ● |
| Campaign mute | — | ●●● | ● | — |
| Job run status / re-run | — | — | ● | ●●● |

●●● essential · ●● important · ● nice to have · — not relevant

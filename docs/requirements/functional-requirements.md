# Anometrics — Functional Requirements

> What the system must **do**. Each requirement has a stable ID, a precise statement ("The system shall …"), the business rules that make it testable, its priority, the user stories it serves, and how it will be verified.

| Field | Value |
| --- | --- |
| Document | `docs/requirements/functional-requirements.md` |
| Version | 0.2 (draft — supersedes the FR list in `02-project-description.md`) |
| Author | Diya Shrivastava |
| Last updated | 2026-12-17 |
| Related | [PRD](PRD.md) · [non-functional-requirements](non-functional-requirements.md) · [user-stories](user-stories.md) · [acceptance-criteria](acceptance-criteria.md) |

---

## 1. Conventions

- **"Shall"** = mandatory for the stated priority. **"Should"** = recommended. **"May"** = optional.
- **Priority**
  - **P0** — needed for the MVP (milestone M4).
  - **P1** — needed for full v1 (milestone M8).
  - **P2** — nice to have in v1; can move to v1.1 without failing the project.
- **Verification**: **U** unit test · **I** integration test · **E** end-to-end test · **M** manual check / demo · **EV** evaluation run.
- IDs never change. A removed requirement is marked *Withdrawn*, not deleted.
- Defaults in this document (window 14, threshold 3.5, lookback 3 days, etc.) are **configurable**; see FR-16 and [configuration in the decision log](../planning/decision-log.md).

## 2. Requirements summary

| ID | Title | Epic | Priority | Stories |
| --- | --- | --- | --- | --- |
| FR-01 | Google Ads API authentication | E2 Ingestion | P1 | US-04 |
| FR-02 | Fetch daily campaign metrics | E2 | P1 | US-05 |
| FR-03 | Paging, streaming and rate-limit handling | E2 | P1 | US-05 |
| FR-04 | Load CSV dataset through a manifest | E2 | P0 | US-06 |
| FR-05 | Idempotent upsert with lookback re-ingest | E2 | P0 | US-05, US-07 |
| FR-06 | Ingestion run audit record | E2 | P0 | US-09 |
| FR-07 | Score metrics against a rolling baseline | E3 Detection | P0 | US-10 |
| FR-08 | Flagging rule with minimum volume | E3 | P0 | US-10, US-12 |
| FR-09 | Store anomaly details | E3 | P0 | US-14, US-23 |
| FR-10 | Alert delivery (in-app P0, email P1) | E4 Alerts | P0 / P1 | US-15 |
| FR-11 | Alert status workflow | E4 | P1 | US-17 |
| FR-12 | KPI cards | E5 Dashboard | P0 | US-20 |
| FR-13 | Trend chart with baseline band | E5 | P0 | US-21, US-23 |
| FR-14 | Alert history with filters | E5 | P0 | US-22 |
| FR-15 | Login and account-level access | E1 Access | P1 | US-01 – US-03 |
| FR-16 | Detection and alert settings | E6 Settings | P1 | US-13, US-24 |
| FR-17 | Gap-filling of zero-activity days | E2 | P0 | US-08 |
| FR-18 | Zero-conversion (tracking failure) rule | E3 | P0 | US-11 |
| FR-19 | One grouped alert per campaign per day | E4 | P1 | US-16 |
| FR-20 | Job run status view | E7 Operations | P1 | US-09, US-25 |
| FR-21 | Campaign mute | E4 | P2 | US-18 |
| FR-22 | Manual re-run and backfill | E7 | P1 | US-26 |
| FR-23 | Campaign and account metadata sync | E2 | P1 | US-27 |
| FR-24 | Unread notification count | E4 | P2 | US-19 |
| FR-25 | Synthetic data generation and anomaly injection | E8 Evaluation | P0 | US-28 |
| FR-26 | Evaluation command | E8 | P1 | US-29 |

Totals: **P0 = 13** (FR-10 counted once), **P1 = 11**, **P2 = 2**.

---

## 3. Detailed requirements

### E2 — Data ingestion

#### FR-01 — Google Ads API authentication · P1
**Statement.** The system shall authenticate to the Google Ads API with **OAuth2 (refresh-token flow)** using a Google Cloud project that has the Google Ads API enabled.

**Rules**
1. Credentials (OAuth client ID, client secret, refresh token, login customer ID) shall be read from environment variables locally and from **Secret Manager** in the cloud. They shall never be stored in the database, logs or the repository.
2. When accessing a client account through a manager account, the **login customer ID** (the manager's ID, without dashes) shall be sent.
3. A developer token shall **not** be required. (Google sunset developer tokens on 9 September 2026; access levels now belong to the Cloud project. See [google-ads-integration](../data/google-ads-integration.md#2-access-model-after-the-developer-token-sunset).)
4. An authentication failure (revoked or expired refresh token) shall fail the run with status `failed`, error code `AUTH_FAILED`, and a message telling the operator how to refresh the token.

**Verification.** I (mocked API), M (one real call to the test account). **Stories:** US-04.

#### FR-02 — Fetch daily campaign metrics · P1
**Statement.** For each linked Google Ads account, the ingest job shall fetch, per campaign per day, **impressions, clicks, cost (micros), conversions, conversion value** using a GAQL query on the `campaign` resource segmented by `segments.date`.

**Rules**
1. The date range shall be `[run_date − lookback_days, run_date − 1]` in the **account's time zone** (default lookback 3; FR-05).
2. Only campaigns not in `REMOVED` status shall be fetched.
3. Returned values shall be mapped exactly as in the [field mapping table](../data/google-ads-integration.md#6-field-mapping).

**Verification.** U (row mapping), I (mocked stream with fixture rows). **Stories:** US-05.

#### FR-03 — Paging, streaming and rate-limit handling · P1
**Statement.** The ingest job shall retrieve complete result sets and recover from temporary rate limiting.

**Rules**
1. Daily metrics shall use **SearchStream**; any use of **Search** shall follow `next_page_token` until it is empty (page size is fixed at 10,000 rows by the API).
2. On `RESOURCE_TEMPORARILY_EXHAUSTED` (QPS rate limit) or transient server errors, the job shall retry with **exponential backoff with jitter**: base 2 s, factor 2, max 5 attempts, honouring any `retry_delay` the API returns.
3. On `RESOURCE_EXHAUSTED` (daily operation quota), the job shall **not** retry; it shall mark the account's run `partial` with error code `QUOTA_EXHAUSTED`.
4. A failure on one account shall not stop other accounts.

**Verification.** U (backoff schedule), I (mock returns 429 twice then success; mock returns quota error). **Stories:** US-05.

#### FR-04 — Load CSV dataset through a manifest · P0
**Statement.** The ingest job shall load a CSV dataset whose structure is described by a **dataset manifest** that follows [dataset-manifest-spec](../data/dataset-manifest-spec.md).

**Rules**
1. The manifest shall be validated before any row is loaded; an invalid manifest stops the run with a list of validation errors.
2. Columns shall be mapped with `column_map`; money columns shall be converted to micros.
3. The file's SHA-256 checksum shall match `checksum_sha256` when present; a mismatch stops the run.
4. Accounts and campaigns that do not exist yet shall be created with `source = dataset`.
5. The loader shall support a **simulated "today"** (`--as-of DATE`) so a historical dataset can be replayed day by day for demos and evaluation.

**Verification.** U (validator, mapping), I (load fixture CSV into test DB). **Stories:** US-06.

#### FR-05 — Idempotent upsert with lookback re-ingest · P0
**Statement.** Rows shall be written to `daily_metrics` with an **upsert** keyed on `(campaign_id, metric_date)`, and every run shall re-fetch the last `lookback_days` (default 3).

**Rules**
1. Running the same ingest twice with the same inputs shall leave the database unchanged after the first run (except `ingested_at`).
2. If a re-fetched value differs from the stored one, the new value replaces it and the row's `revision` counter increases by one.
3. If a revised row belongs to a day that already has an anomaly, detection for that day shall be re-evaluated on the next detect run (FR-07 rule 6).

**Verification.** I (run twice, compare tables; change a fixture value, check revision). **Stories:** US-05, US-07.

#### FR-06 — Ingestion run audit record · P0
**Statement.** Every ingest and detect run shall write a record to `job_runs` with run ID, job type, source, account, started/finished time, rows read, rows upserted, status (`running`, `succeeded`, `partial`, `failed`) and error code/message.

**Verification.** I. **Stories:** US-09.

#### FR-17 — Gap-filling of zero-activity days · P0
**Statement.** After a **successful** fetch for an account, the ingest job shall insert zero-value rows for every `ENABLED` campaign and every date in the fetched range that returned no row.

**Why.** When a report is segmented by date, the Google Ads API omits rows whose selected metrics are all zero. Without gap-filling, a campaign that stops completely would look like "no data" instead of "dropped to zero", and the most serious failures (F5, F7) would be missed.

**Rules**
1. Gap-filling shall happen only when the account's fetch status is `succeeded`; after a `failed` or `partial` fetch, missing days stay missing (unknown ≠ zero).
2. Filled rows shall carry `is_filled = true` so they can be told apart.
3. Gap-filling shall not apply before a campaign's first ever non-zero day (no history yet).

**Verification.** U, I (fixture with a missing date). **Stories:** US-08.

#### FR-23 — Campaign and account metadata sync · P1
**Statement.** Each ingest run shall update account name, currency, time zone and each campaign's name and status from the source.

**Rules.** Renames keep the same internal ID (matched on external ID). Campaigns that change to `PAUSED` stay visible but are excluded from gap-filling and detection from the date of the change.

**Verification.** I. **Stories:** US-27.

### E3 — Detection

#### FR-07 — Score metrics against a rolling baseline · P0
**Statement.** The detect job shall score, for each active campaign and each target date, the metrics **cost, clicks, impressions, CTR, CPC, conversions, CVR, CPA** against a rolling baseline, using the method configured for the account.

**Rules**
1. **Baseline window**: the `W` most recent **clean** days before the target date (default W = 14), searching back at most `2W` days.
2. **Clean day**: a day without a stored anomaly on that metric for that campaign, and not a filled day before the campaign's first activity.
3. **Minimum history**: if fewer than `min_history_days` clean days exist (default 7), the metric is skipped with reason `INSUFFICIENT_HISTORY`.
4. **Methods**: `zscore` (mean, sample standard deviation) or `mad` (median, MAD, robust z). Formulas, σ floor and worked examples are in [detection-method](../detection/detection-method.md).
5. **Target dates**: volume and cost metrics are scored for `run_date − 1`. General conversion metrics (conversions, CVR, CPA) are scored with a **conversion lag** (default 2 days, i.e. `run_date − 2`) because late conversions are still arriving; the zero-conversion rule (FR-18) runs on `run_date − 1`.
6. If a day's metrics were revised (FR-05 rule 3), its scores shall be recomputed; anomalies that no longer meet the rule shall be marked `retracted` and their alert updated (not silently deleted).

**Verification.** U (formulas, window selection, property tests), EV. **Stories:** US-10.

#### FR-08 — Flagging rule with minimum volume · P0
**Statement.** A metric on a target date shall be flagged as an anomaly when **|z| ≥ threshold** (default 3.5) **and** the campaign passes the metric's minimum-volume rule.

**Default minimum-volume rules** (configurable)

| Metric | Skip unless |
| --- | --- |
| CTR | baseline mean impressions ≥ 500/day |
| CPC | baseline mean clicks ≥ 20/day |
| CVR, CPA | baseline mean clicks ≥ 30/day **and** baseline mean conversions ≥ 2/day |
| conversions | baseline mean conversions ≥ 2/day |
| cost, clicks, impressions | baseline mean cost ≥ 1 currency unit/day |

Skipped metrics are recorded with reason `LOW_VOLUME` in the detection run summary (not as anomalies).

**Verification.** U, EV. **Stories:** US-10, US-12.

#### FR-09 — Store anomaly details · P0
**Statement.** Each anomaly shall be stored with: campaign, metric date, metric, direction (`spike`/`drop`), observed value, baseline value (mean or median), spread (σ or MAD), effective spread after floor, z-score, ratio (observed ÷ baseline), baseline window start/end, number of baseline days, method, rule (`zscore`, `mad`, `zero_conversion`), severity, status (`active`/`retracted`), detection run ID.

**Verification.** I. **Stories:** US-14, US-23.

#### FR-18 — Zero-conversion (tracking failure) rule · P0
**Statement.** The detect job shall raise a **critical** anomaly with rule `zero_conversion` when, for `run_date − 1`, a campaign records **0 conversions** while:
1. its baseline mean conversions is **≥ 3/day**, and
2. its clicks that day are **≥ 50% of its baseline mean clicks** (traffic is still arriving).

**Why.** A broken conversion tag (F5) or checkout outage (F6) shows exactly this pattern, and it must be caught the next morning, before the conversion lag would allow the general rule to run. Under a Poisson model, the chance of a true zero when 3 are expected is about e⁻³ ≈ 5%, and much lower for larger baselines, so the rule is selective. The message says "possible tracking problem" because it cannot prove the cause.

**Verification.** U, EV (planted `zero_out` anomaly). **Stories:** US-11.

### E4 — Alerts

#### FR-10 — Alert delivery · P0 (in-app) / P1 (email)
**Statement.** For each new alert, the system shall create an **in-app notification** for every user linked to the account and, if email is enabled for the account, send an **email**, using the templates in [alert-message-spec](../detection/alert-message-spec.md).

**Rules**
1. Message headline example: *"Spend is 3.2× the 14-day average for Campaign X (₹12,400 vs ₹3,880)."*
2. Every message shall include campaign, account, metric, observed value, baseline value, window, date, severity and a "what to check" line.
3. Email failures shall be retried up to 3 times; final failures are recorded on the notification with status `failed` and shown in the UI. The in-app notification is created regardless.
4. **Info**-severity alerts (favourable changes) shall be in-app only by default.

**Verification.** U (template rendering), I (fake SMTP), M. **Stories:** US-15.

#### FR-11 — Alert status workflow · P1
**Statement.** A user shall be able to change an alert's status from `open` to `acknowledged`, `dismissed` or `false_positive`, and from `acknowledged` to `dismissed` or `false_positive`, with an optional note.

**Rules.** Each change records who and when. `false_positive` alerts are counted in the evaluation of real-use precision. Status changes are allowed only on accounts linked to the user.

**Verification.** U (state machine), I. **Stories:** US-17.

#### FR-19 — One grouped alert per campaign per day · P1
**Statement.** All active anomalies for the same campaign and metric date shall be grouped into **one alert**; its severity is the **highest** severity among them, and its headline describes the most severe anomaly, with the others listed below. **Exception (D26):** `cpa` and `cvr` anomalies are evidence only: they join an alert only when `cost`, `clicks`, `impressions` or `conversions` is also anomalous that day, and they never open an alert, raise its severity or lead the headline.

**Rules.** If a later run adds an anomaly to an existing alert, the alert is updated (not duplicated) and a new notification is sent only if severity increases. Unique key: `(campaign_id, metric_date)`.

**Verification.** U, I. **Stories:** US-16.

#### FR-21 — Campaign mute · P2
**Statement.** A user shall be able to mute alerts for a campaign for 1, 3, 7 or 14 days. Detection still runs and stores anomalies, but no notifications are sent while muted; muted alerts are visible in history with a "muted" label.

**Verification.** I. **Stories:** US-18.

#### FR-24 — Unread notification count · P2
**Statement.** The UI shall show the number of unread in-app notifications for the current user and mark them read when opened.

**Verification.** E. **Stories:** US-19.

### E5 — Dashboard

#### FR-12 — KPI cards · P0
**Statement.** For a selected account and date range (default last 7 days), the dashboard shall show cards for **spend, clicks, conversions, CPA** (and CTR as a secondary card), each with the value and the change versus the previous period of equal length (absolute and %).

**Rules.** Ratios are computed from summed numerators and denominators (e.g. CPA = Σcost ÷ Σconversions), never by averaging daily ratios. Division by zero shows "—".

**Verification.** U (aggregation), E. **Stories:** US-20.

#### FR-13 — Trend chart with baseline band · P0
**Statement.** For a selected campaign and metric, the dashboard shall show a daily line chart with the rolling baseline line, a shaded band of **baseline ± threshold × spread**, and markers on anomaly days that open the alert detail.

**Rules.** Filled (zero) days are drawn as normal points; days with missing data are drawn as gaps. Colour is not the only signal: anomaly markers also differ in shape (NFR-10).

**Verification.** E, M. **Stories:** US-21, US-23.

#### FR-14 — Alert history with filters · P0
**Statement.** The dashboard shall list alerts for the user's accounts, newest first by default, with filters for account, campaign, metric, severity, status and date range, sorting by date or severity, and paging (default 25 per page).

**Verification.** I (API filters), E. **Stories:** US-22.

### E1 — Access

#### FR-15 — Login and account-level access · P1
**Statement.** Users shall log in with email and password. Each API request (except login, refresh and health checks) shall require a valid access token, and every data query shall be limited to accounts linked to the user.

**Rules**
1. Passwords hashed with **argon2id**; minimum length 10.
2. Access token lifetime 15 minutes; refresh token 7 days in an `HttpOnly`, `Secure`, `SameSite=Strict` cookie; logout revokes the refresh token.
3. Five failed logins within 10 minutes lock login for that email for 10 minutes.
4. Requests for an account the user is not linked to return **404** (not 403), so account IDs are not revealed.
5. Users are created by a CLI command (no public sign-up in v1).

**Verification.** U, I (cross-account access test), E. **Stories:** US-01, US-02, US-03.

### E6 — Settings

#### FR-16 — Detection and alert settings · P1
**Statement.** A user shall be able to view and change, per account: baseline window (7–56 days), threshold (2.0–5.0), method (`zscore`/`mad`), minimum history days, minimum-volume values, conversion lag (0–7 days), and alert channels (in-app, email) with the email recipient list.

**Rules.** Invalid values are rejected with field-level messages. Changes apply from the next detect run; past anomalies are not recomputed unless a backfill is run (FR-22). Every change is recorded in `settings_history`.

**Verification.** U (validation), I, E. **Stories:** US-13, US-24.

### E7 — Operations

#### FR-20 — Job run status view · P1
**Statement.** The UI shall show the last 30 ingest and detect runs with status, duration, row counts and error message, and flag the dashboard with a banner if the latest scheduled run failed or did not run in the last 26 hours.

**Verification.** I, E. **Stories:** US-09, US-25.

#### FR-22 — Manual re-run and backfill · P1
**Statement.** An operator shall be able to run, from the CLI (and from an admin-only API endpoint), `ingest` and `detect` for a chosen account and date range, with a `--dry-run` option that reports what would change without writing.

**Rules.** Backfill uses the same idempotent code path as scheduled runs. Two runs of the same job type on the same account cannot run at the same time (database advisory lock).

**Verification.** I. **Stories:** US-26.

### E8 — Evaluation

#### FR-25 — Synthetic data generation and anomaly injection · P0
**Statement.** A CLI command shall generate a synthetic multi-account, multi-campaign daily dataset from a manifest (trend, weekly seasonality, noise, seed), inject the anomalies listed in the manifest, and write the CSV, a `labels.csv` ground-truth file and the checksum.

**Verification.** U (same seed → same file), I. **Stories:** US-28.

#### FR-26 — Evaluation command · P1
**Statement.** A CLI command shall replay a labelled dataset day by day through ingest and detection, compare anomalies with `labels.csv`, and write precision, recall, F1, detection delay and false alarms per campaign-month, for a grid of methods, windows and thresholds, to `docs/evaluation/experiment-log.md` and a CSV.

**Rules.** A detection matches a label when campaign and metric match and the detection date is within the label's date range + 1 day. Each run records the manifest ID, checksum, settings and git commit hash.

**Verification.** I, EV. **Stories:** US-29.

---

## 4. Traceability snapshot

| FR | Design doc | Planned test level |
| --- | --- | --- |
| FR-01 – FR-03, FR-23 | [google-ads-integration](../data/google-ads-integration.md) | U, I, M |
| FR-04, FR-25, FR-26 | [dataset-manifest-spec](../data/dataset-manifest-spec.md) | U, I, EV |
| FR-05, FR-06, FR-17, FR-22 | [data-flow](../architecture/data-flow.md), [database-design](../architecture/database-design.md) | I |
| FR-07, FR-08, FR-09, FR-18 | [detection-method](../detection/detection-method.md) | U, EV |
| FR-10, FR-11, FR-19, FR-21, FR-24 | [alert-message-spec](../detection/alert-message-spec.md), [api-design](../architecture/api-design.md) | U, I, E |
| FR-12 – FR-16, FR-20 | [api-design](../architecture/api-design.md), [architecture](../architecture/architecture.md) | I, E |

A full matrix (FR → story → test case → module) will live in `requirements/traceability-matrix.md` once test cases are written.

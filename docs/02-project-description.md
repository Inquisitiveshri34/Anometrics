# Anometrics — Project Description

> Detailed design behind [01-project-overview.md](01-project-overview.md): pipeline, design decisions, requirements, data and manifest spec, evaluation plan, deliverables, risks.

**Status:** Planned · **Author:** Diya Shrivastava

> **Note (2026-12-17):** this file is the design summary. Sections 2–5 and 8 have been expanded into their own documents, which take precedence where they differ: [decision-log](planning/decision-log.md) (D1–D22), [functional-requirements](requirements/functional-requirements.md) (FR-01–FR-26), [non-functional-requirements](requirements/non-functional-requirements.md) (NFR-01–NFR-16), [database-design](architecture/database-design.md), [dataset-manifest-spec](data/dataset-manifest-spec.md) and [risk-register](planning/risk-register.md) (R1–R18).

---

## 1. Pipeline

```mermaid
flowchart LR
    subgraph EXT[External sources]
        GA[Google Ads API<br/>test account]
        DS[Public / synthetic<br/>ads dataset + manifest]
    end

    subgraph APP[Deployable unit · Docker / Cloud Run]
        ING[1 · Ingest job<br/>OAuth2 · paging · backoff]
        DB[(2 · PostgreSQL<br/>accounts · campaigns<br/>daily_metrics · alerts)]
        DET[3 · Detect job<br/>rolling baseline · z-score]
        ALR[4 · Alert service<br/>email · in-app]
        API[FastAPI<br/>REST + auth]
        UI[5 · Angular dashboard<br/>KPIs · trends · alert history]
    end

    SCH[Cloud Scheduler / cron] -->|daily trigger| ING
    GA --> ING
    DS --> ING
    ING -->|idempotent upsert| DB
    SCH -->|after ingest| DET
    DB --> DET
    DET -->|anomaly rows| DB
    DET --> ALR
    ALR -->|email| USR[Advertiser / analyst]
    DB --> API --> UI --> USR

    classDef user fill:#FDE7D3,stroke:#E8833A,color:#7A3E0F
    classDef ui fill:#DCEBFA,stroke:#2F75B5,color:#1F4E79
    classDef data fill:#DFF2E1,stroke:#3C9A4B,color:#1E5B28
    classDef job fill:#FFF4CC,stroke:#C9A100,color:#6B5600
    classDef ext fill:#ECECEC,stroke:#808080,color:#333333
    class USR user
    class UI,API ui
    class DB,DS data
    class ING,DET,ALR,SCH job
    class GA ext
```

Colour key: users orange · apps / UI blue · data green · jobs and pipelines yellow · external services grey. No AI component in v1.

**Flow in one line:** the scheduler triggers ingest → rows are upserted into PostgreSQL → the detect job scores yesterday's data against each campaign's baseline → anomalies are saved and sent as alerts → the dashboard reads everything through the FastAPI layer.

---

## 2. Key design decisions

| # | Decision | Why | Alternative considered |
| --- | --- | --- | --- |
| D1 | **Rolling 14-day baseline with z-score**, plus a **ratio rule** ("3.2× the average") in the alert text | Easy to explain to a non-technical client; no training needed; works from day 15 | Prophet / ARIMA forecasts (better seasonality handling but harder to explain); Isolation Forest (works across many metrics but gives no plain-language reason) |
| D2 | **Robust option: median + MAD** behind a config flag | A single past spike inflates the mean and standard deviation and hides the next spike; median and MAD resist that | Plain mean / std only |
| D3 | **Baseline excludes the day being scored** and earlier flagged days | Stops an anomaly from raising its own baseline | Including all days (simpler but weaker) |
| D4 | **Minimum-volume rule** (e.g. skip CVR checks below N clicks) | A campaign going from 1 to 3 conversions is noise, not a 3× event | Same thresholds for all campaigns |
| D5 | **Re-ingest a lookback window** (last 3 days) on every run | Ad platforms credit conversions late, so yesterday's numbers change; re-pulling corrects them | Pull yesterday only (would report false conversion drops) |
| D6 | **Idempotent upsert** keyed on `(campaign_id, metric_date)` | Re-runs and retries never create duplicate rows | Append-only inserts |
| D7 | **Money stored as integer micros** (`BIGINT`) | Matches the Google Ads API `cost_micros` field; no floating-point rounding | `NUMERIC` / `FLOAT` |
| D8 | **Ratio metrics (CTR, CPC, CVR, CPA) calculated, not stored** | One source of truth; no stale derived values | Stored columns updated by the job |
| D9 | **One anomaly per campaign + metric + day; one grouped alert per campaign + day**, with severity levels | Prevents duplicate anomalies on retries and one incident producing several alerts | Alert on every detection pass |
| D10 | **Scheduled jobs separate from the web API** (Cloud Run Jobs + Cloud Scheduler; cron container locally) | The API stays responsive; jobs can be retried on their own | Background tasks inside FastAPI |
| D11 | **FastAPI + Pydantic** backend | Typed request/response models, automatic OpenAPI docs, fits the Python data code | Django REST (heavier), Node/Express (splits the language from the detection code) |
| D12 | **Pluggable source adapters** (`GoogleAdsSource`, `CsvDatasetSource`) behind one interface | The same pipeline runs on the live API or on a dataset with known anomalies | Hard-coding one source |

---

## 3. Functional requirements

| ID | Requirement |
| --- | --- |
| **FR-01** | The system shall authenticate with the Google Ads API using **OAuth2** (refresh-token flow) through a Google Cloud project with the Google Ads API enabled; credentials are held in environment secrets. No developer token is needed (Google sunset developer tokens on 9 September 2026). |
| **FR-02** | The ingest job shall fetch daily **impressions, clicks, cost, conversions and conversion value** per campaign using a GAQL query segmented by `segments.date`. |
| **FR-03** | The ingest job shall handle **pagination** (page tokens, or a streaming search) and **rate-limit errors** with exponential backoff and a maximum retry count. |
| **FR-04** | The ingest job shall also load data from a **CSV dataset described by a manifest** (Section 5). |
| **FR-05** | The ingest job shall **upsert** rows on `(campaign_id, metric_date)` and re-ingest the last **3 days** on every run. |
| **FR-06** | Every ingest run shall write a `job_runs` record (start, end, rows, status, error message). |
| **FR-07** | The detect job shall score each campaign's latest day for **spend, clicks, CTR, CPC, conversions and CVR** against a configurable rolling baseline (default 14 days). |
| **FR-08** | The detect job shall flag an anomaly when \|z\| ≥ the threshold (default 3) **and** the campaign passes the minimum-volume rule. |
| **FR-09** | Each anomaly shall store the metric, direction (spike/drop), observed value, baseline value, z-score, ratio and severity. |
| **FR-10** | The alert service shall send an **email** and create an **in-app notification** with a one-sentence explanation, e.g. *"Spend is 3.2× the 14-day average for Campaign X (₹12,400 vs ₹3,880)."* |
| **FR-11** | Users shall be able to **acknowledge, dismiss or mark as false positive** each alert. |
| **FR-12** | The dashboard shall show **KPI cards** (spend, clicks, conversions, CPA) with change versus the previous period. |
| **FR-13** | The dashboard shall show a **trend chart** per campaign with the baseline band and anomaly markers. |
| **FR-14** | The dashboard shall show an **alert history** that can be filtered by campaign, metric, severity and status. |
| **FR-15** | Users shall **log in** (email + password with hashed storage, or Google sign-in) and see only accounts they are linked to. |
| **FR-16** | Users shall be able to change the **threshold, baseline window and alert channel** per account. |

## 4. Non-functional requirements

| ID | Category | Requirement |
| --- | --- | --- |
| **NFR-01** | Timeliness | Alerts for a day's data are sent within one scheduled run of that data arriving. |
| **NFR-02** | Reliability | Ingest and detect jobs are **idempotent**; a re-run gives the same database state and no duplicate alerts. |
| **NFR-03** | Security | No secrets in the repo; credentials come from environment variables / Secret Manager; passwords hashed (bcrypt / argon2); every API route except login requires a token. |
| **NFR-04** | Data isolation | Every query is filtered by the user's linked accounts; tested with a cross-account access test. |
| **NFR-05** | Explainability | Every alert names the campaign, metric, observed value, baseline value and window. Alerts never show a bare score. |
| **NFR-06** | Performance | Dashboard API responses return within about a second on the demo dataset; `daily_metrics` is indexed on `(campaign_id, metric_date)`. |
| **NFR-07** | Testability | Detection logic is pure functions with unit tests; API has integration tests against a test PostgreSQL in CI. |
| **NFR-08** | Portability | `docker compose up` runs the database, API, UI and a local scheduler. |
| **NFR-09** | Observability | Structured JSON logs; each job logs its run ID, row counts and duration; failed runs are visible in the UI. |
| **NFR-10** | Accessibility | Dashboard uses readable contrast, keyboard-navigable tables, and does not rely on colour alone for alert severity. |

---

## 5. Data and manifest spec

### 5.1 Tables

| Table | Key columns | Design choices |
| --- | --- | --- |
| `users` | `id` PK, `email` unique, `password_hash`, `created_at` | Hashed passwords only. |
| `accounts` | `id` PK, `external_id` unique, `name`, `currency`, `timezone`, `source` (`google_ads` / `dataset`) | Timezone stored so "a day" means the account's day. |
| `user_accounts` | `user_id` FK, `account_id` FK, PK on both | N:N link; cascade delete on user. |
| `campaigns` | `id` PK, `account_id` FK, `external_id`, `name`, `status`, unique `(account_id, external_id)` | 1 account : N campaigns; restrict delete while metrics exist. |
| `daily_metrics` | `campaign_id` FK, `metric_date`, `impressions`, `clicks`, `cost_micros` BIGINT, `conversions` NUMERIC, `conversion_value_micros` BIGINT, `ingested_at`; PK `(campaign_id, metric_date)` | Upsert target. CTR, CPC, CVR, CPA are **(C) calculated** in queries or a view. |
| `anomalies` | `id` PK, `campaign_id` FK, `metric_date`, `metric`, `direction`, `observed`, `baseline`, `z_score`, `ratio`, `severity`, `method`, unique `(campaign_id, metric_date, metric)` | Unique key enforces D9. `observed`, `baseline`, `z_score`, `ratio` are **(C)**. |
| `alerts` | `id` PK, `account_id`, `campaign_id` FK, `metric_date`, `severity`, `headline`, `status` (`open` / `acknowledged` / `dismissed` / `false_positive` / `retracted`); unique `(campaign_id, metric_date)` | Groups a day's anomalies (D9). `headline` is **(R)**, built from a template. `false_positive` feeds evaluation. |
| `notifications` | `id` PK, `alert_id` FK, `user_id` FK, `channel` (`in_app` / `email`), `status`, `sent_at`, `read_at` | One per user/recipient per channel; unique key prevents duplicate sends. |
| `detection_settings` | `account_id` PK/FK, `window_days`, `z_threshold`, `min_clicks`, `method` (`zscore` / `mad`), `channels` | Defaults: 14, 3.0, 30, `zscore`, email + in-app. |
| `job_runs` | `id` PK, `job_type`, `source`, `account_id`, `started_at`, `finished_at`, row counts, `status`, `error_code`, `error_message` | Audit trail for ingest, detect and notify (NFR-09). |

**View `v_campaign_daily`:** joins `daily_metrics` with `campaigns` and computes `ctr = clicks / NULLIF(impressions, 0)`, `cpc`, `cvr`, `cpa`, so the dashboard and detector use the same formulas.

**Access rule:** every API query joins through `user_accounts`. The API never takes an `account_id` from the client without checking that link.

### 5.2 Dataset manifest (`data/manifest.yaml`)

Each dataset used for ingest or evaluation has a manifest, so it is clear where the data came from, how its columns map to the schema, and which anomalies were planted in it.

```yaml
dataset_id: synthetic_v1
source: synthetic            # synthetic | public | google_ads_export
description: 3 accounts, 12 campaigns, 120 days, weekly seasonality
licence: generated           # or the public dataset's licence
file: data/raw/synthetic_v1.csv   # not committed; regenerate with scripts/generate.py
seed: 42
date_range: { start: 2026-01-01, end: 2026-04-30 }
timezone: Asia/Kolkata
currency: INR
column_map:                  # dataset column -> daily_metrics column
  date: metric_date
  campaign: campaign_external_id
  account: account_external_id
  impr: impressions
  clicks: clicks
  spend: cost            # converted to cost_micros on load
  conv: conversions
injected_anomalies:          # ground truth for evaluation
  - { campaign: C-03, date: 2026-02-14, metric: spend,       type: spike, factor: 3.2 }
  - { campaign: C-07, date: 2026-03-02, metric: conversions, type: drop,  factor: 0.0, duration_days: 3 }
  - { campaign: C-10, date: 2026-04-05, metric: cpc,         type: spike, factor: 2.0 }
checksum_sha256: <filled by scripts/generate.py>
```

**Rules:** raw data files are never committed. The manifest and the generator script are committed so any dataset can be rebuilt exactly. A public dataset gets the same manifest with `injected_anomalies` empty, or with anomalies added by `scripts/inject.py`.

---

## 6. Evaluation plan

The detector is tested against datasets whose anomalies are known in advance (the manifest's `injected_anomalies`).

| What is measured | How | Target (provisional, revisit after the first run) |
| --- | --- | --- |
| **Recall** | Share of injected anomalies flagged on the right campaign, metric and date | Catch all planted spikes ≥ 3× and full conversion drops |
| **Precision** | Flagged anomalies that match an injected one ÷ all flags on the synthetic set | Measure and report; tune threshold so false alarms stay few per campaign per month |
| **Detection delay** | Days between the anomaly date and the first alert | 0–1 days (same run, or the next after the lookback correction) |
| **Method comparison** | Run z-score vs median/MAD on the same manifest; also vary window (7/14/28) and threshold (2.5/3/3.5) | Report a table and pick the default from it |
| **Seasonality check** | Synthetic data with weekend dips: count false alarms on normal weekends | Record the count; if high, add a same-weekday baseline in v1.1 |
| **Explanation check** | Every alert message has campaign, metric, observed, baseline, window; reviewed by a non-technical reader | 100% of alerts pass the template check |
| **Software tests** | `pytest` unit tests for detection maths and the alert template; API integration tests; Angular component tests; cross-account access test | All pass in CI on every push |
| **Ingest resilience** | Mock API returns paged results, a rate-limit error and a timeout | Job retries, finishes, and logs the run correctly |

Results go in `docs/evaluation.md` with the exact manifest, settings and commit hash used. No numbers are reported until the run has been done.

---

## 7. Deliverables

| # | Deliverable | Location |
| --- | --- | --- |
| 1 | Public GitHub repo with README, architecture diagram and setup guide | `github.com/Inquisitiveshri34/anometrics` |
| 2 | FastAPI backend: source adapters, ingest job, detect job, alert service, REST API with auth | `backend/` |
| 3 | Angular + TypeScript dashboard: KPI cards, trend chart with baseline band, alert history, settings | `frontend/` |
| 4 | PostgreSQL schema as migrations (Alembic) plus the `v_campaign_daily` view | `backend/migrations/` |
| 5 | Synthetic data generator, anomaly injector and manifests | `scripts/`, `data/manifest*.yaml` |
| 6 | Test suites (backend and frontend) and a GitHub Actions workflow: lint → test → build images → deploy | `tests/`, `.github/workflows/` |
| 7 | `docker-compose.yml` for local runs; Cloud Run service + Cloud Run Job + Cloud Scheduler for the live demo | repo root, `deploy/` |
| 8 | Evaluation report with the method comparison table | `docs/evaluation.md` |
| 9 | Docs set: `01-project-overview.md`, `02-project-description.md`, architecture, data design, API reference (auto-generated OpenAPI) | `docs/` |
| 10 | Short demo video: an injected spike → alert email → dashboard drill-down | linked from README |

---

## 8. Risks and mitigations

| # | Risk | Impact | Likelihood | Mitigation |
| --- | --- | --- | --- | --- |
| R1 | Google Ads **test accounts have no real traffic**, so metrics come back empty | Detection can't be shown on API data | High | Use the API path to prove OAuth2, paging and backoff; run detection and the demo on the manifest-described synthetic / public dataset (D12). |
| R2 | **Developer-token or OAuth setup delays** | Ingest from the API is blocked | Medium | Build the CSV adapter first; API adapter is a separate milestone with mocked tests. |
| R3 | **Late conversion attribution** makes yesterday's conversions look like a drop | False conversion-drop alerts | High | Lookback re-ingest (D5); option to score conversions one day later than spend. |
| R4 | **Weekly seasonality** (weekend dips) triggers false alarms | Alert fatigue | Medium | Measure in evaluation; add same-weekday baseline or a seasonal method if needed. |
| R5 | **Small campaigns** give unstable ratios | Noisy alerts | High | Minimum-volume rule (D4); median/MAD option (D2). |
| R6 | **Too many alerts** when several metrics move together (e.g. spend and clicks both spike) | Users ignore alerts | Medium | One alert per campaign per day that groups related metrics; severity levels; dedupe key (D9). |
| R7 | **Secrets leaked** in the repo or logs | Account compromise | Low | `.env.example` only, Secret Manager in cloud, secret scanning on GitHub, logs never print tokens. |
| R8 | **Email deliverability** (alerts land in spam or the free tier limits sending) | Alerts missed | Medium | In-app notifications are the primary channel; email through a transactional provider's free tier; show send status in the UI. |
| R9 | **Cloud costs** from always-on services | Unexpected bill | Low | Cloud Run scales to zero; jobs run once a day; set a billing budget alert. |
| R10 | **Scope creep** (ML forecasting, more ad platforms) | Project never ships | Medium | v1 scope fixed in the overview; extras listed under Roadmap only. |

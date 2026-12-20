# Anometrics — Data Flow

> How data moves through Anometrics, from a scheduler tick to an alert on a user's phone, step by step: inputs, outputs, tables touched, failure handling and the rules that must always hold. Also covers the user-driven flows (viewing the dashboard, changing an alert's status) and the operator flows (backfill, evaluation replay).

| Field | Value |
| --- | --- |
| Document | `docs/architecture/data-flow.md` |
| Version | 0.1 (draft) |
| Author | Diya Shrivastava |
| Last updated | 2026-12-17 |
| Related | [architecture](architecture.md) · [database-design](database-design.md) · [detection-method](../detection/detection-method.md) · [google-ads-integration](../data/google-ads-integration.md) |

---

## 1. The daily pipeline at a glance

```mermaid
flowchart LR
    subgraph ING["Ingest · steps 1–4"]
        direction TB
        n1["① Trigger<br/>Cloud Scheduler 06:30 IST<br/>starts pipeline job"] --> n2["② Plan<br/>list accounts · date range<br/>per account time zone"]
        n2 --> n3["③ Fetch<br/>source adapter returns<br/>MetricRows"]
        n3 --> n4["④ Store<br/>upsert · gap-fill ·<br/>metadata sync"]
    end
    subgraph OUT["Detect · notify · display · steps 5–8"]
        direction BT
        n5["⑤ Score<br/>baseline per campaign<br/>× metric · rules"] --> n6["⑥ Record<br/>anomalies · grouped<br/>alerts"]
        n6 --> n7["⑦ Notify<br/>in-app + email<br/>with retries"]
        n7 --> n8["⑧ Display<br/>API → dashboard ·<br/>user acts on alert"]
    end
    ING ==>|dirty dates| OUT

    classDef job fill:#FFF4CC,stroke:#C9A100,color:#6B5600
    classDef data fill:#DFF2E1,stroke:#3C9A4B,color:#1E5B28
    classDef ui fill:#DCEBFA,stroke:#2F75B5,color:#1F4E79
    classDef ext fill:#ECECEC,stroke:#808080,color:#333333
    class n1,n2,n5 job
    class n3 ext
    class n4,n6 data
    class n7,n8 ui
```

Steps 1–4 are **ingest**, 5–6 are **detect**, 7 is **notify**, 8 is the **read path**. One Cloud Run job runs steps 1–7 in order (decision D16).

---

## 2. Step-by-step

### Step 1 — Trigger
| | |
| --- | --- |
| **Actor** | Cloud Scheduler (cloud) / local scheduler container / operator CLI |
| **Input** | Cron `30 6 * * *` in Asia/Kolkata (configurable) |
| **Action** | Starts `anometrics pipeline`. Generates a **pipeline run ID**. |
| **Output** | `job_runs` row: type `pipeline`, status `running` |
| **Failure** | Job fails to start → no `job_runs` row → the stale-data check (FR-20) shows a banner after 26 h; a log-based alert emails the operator |

### Step 2 — Plan
| | |
| --- | --- |
| **Input** | `accounts` table (active accounts), `detection_settings` (lookback, conversion lag) |
| **Action** | For each account: compute `today_local = now() in account.timezone`; ingest range = `[today_local − lookback_days, today_local − 1]` (default 3 days). Acquire advisory lock `(ingest, account_id)` (`jobs/locks.py`). Planning lives in `jobs/ingest.py` (`IngestJob`); date helpers in `core/timeutil.py`. First load starts at `source.earliest_date` (else 90 days back); later runs start `lookback_days` back. |
| **Output** | List of `(account, start_date, end_date)` work items |
| **Failure** | Lock not acquired (another run active) → skip account, record `skipped_locked` |

### Step 3 — Fetch
| | |
| --- | --- |
| **Input** | Work item; credentials from environment/Secret Manager |
| **Action** | Source adapter (`sources/`): **Google Ads** → refresh campaign list and account metadata, run one GAQL **SearchStream** for daily metrics over the range; **Dataset** → read and validate the manifest, filter rows to the range (and to `--as-of` when replaying). |
| **Output** | Stream of `MetricRow` + `CampaignInfo` + `AccountInfo` |
| **Failure** | Rate limit → backoff and retry (FR-03). Quota exhausted → account `partial`. Auth error → account `failed` (`AUTH_FAILED`). Other errors → account `failed` with message. Other accounts continue. |

### Step 4 — Store
| | |
| --- | --- |
| **Input** | Rows from step 3 |
| **Action** (one transaction per account) | 1) Upsert account and campaign metadata (names, status, currency, time zone) — FR-23. 2) **Upsert** `daily_metrics` on `(campaign_id, metric_date)`; if a value changed, bump `revision` and add the date to `revised_dates` — FR-05. 3) If the fetch **succeeded**, **gap-fill** zero rows for `ENABLED` campaigns with no row on a date in range (after their first active day) — FR-17. 4) Update `job_runs` counts. Implemented by `IngestJob._work` with `repositories/accounts.py`, `campaigns.py`, `metrics.py` (`upsert_daily_metrics`, `gap_fill`) and `jobs.py` (parent/child run records). |
| **Output** | Updated `accounts`, `campaigns`, `daily_metrics`; list of **dirty dates** (new or revised) per campaign |
| **Failure** | Any DB error → rollback that account's transaction, mark it `failed`, continue |

### Step 5 — Score
| | |
| --- | --- |
| **Input** | Per campaign: dirty dates + the standard target dates (`yesterday` for volume metrics and the zero-conversion rule; `today − conversion_lag − 1` for conversion metrics); history from `v_campaign_daily`; existing anomalies (to exclude from baselines); account settings |
| **Action** | Call the **pure** `detect.score_campaign(series, settings, target_dates, flagged_days)` for each campaign. It selects the baseline window, computes baseline and spread, z-score, ratio, applies minimum-volume and minimum-history rules, the zero-conversion rule, and severity. See [detection-method](../detection/detection-method.md). |
| **Output** | `ScoreResult` list: anomalies, skipped metrics with reasons, and anomalies that should be **retracted** (a revised day no longer meets the rule) |
| **Implemented by** | `jobs/detect.py` (`DetectJob`): per account under the advisory lock `detect:<account_id>`, one `detect` run record per account (child of the pipeline run); `run_date` = `--as-of` or the account's local today. Series come from `repositories/anomalies.py` (`load_series`, `load_active_flagged`) for `[run_date − 2·W − 7, run_date − 1]`, reaching back 2·W before the oldest target when a revised day is older; settings via `repositories/settings.py`. Each campaign runs in its own savepoint, so one failing campaign is counted in the run details and the others continue. |
| **Failure** | Exceptions are bugs, not data issues → campaign recorded as `failed` in run summary; other campaigns continue |

### Step 6 — Record
| | |
| --- | --- |
| **Input** | Score results |
| **Action** | 1) Upsert `anomalies` on `(campaign_id, metric_date, metric)`. 2) Mark retracted anomalies `status = retracted`. 3) Upsert one `alerts` row per `(campaign_id, metric_date)` grouping its active anomalies; severity = max; headline anomaly = most severe (FR-19). 4) If an alert's last active anomaly is retracted, set alert `status = retracted`. 5) Decide which alerts need a **notification**: new alerts, and alerts whose severity increased. Skip if the campaign is muted (FR-21). |
| **Output** | `anomalies`, `alerts` rows; list of `alert_id`s to notify |
| **Implemented by** | `repositories/anomalies.py` (`upsert_anomaly`, `retract`) and `repositories/alerts.py` (`sync_alert`): events `created`, `anomaly_added`, `severity_increased`, `retracted` (and `status_changed` when a retracted alert reopens). Grouping rules live in the pure `alerts/grouping.py` (headline choice, `should_notify`); the minimal headline in `alerts/templates/headlines.py` (PR-20 replaces it). A muted campaign gets `is_muted = true` alerts and no notification. Re-running with unchanged data writes nothing. |
| **Failure** | Per-campaign transaction; rollback and record on error |

### Step 7 — Notify
| | |
| --- | --- |
| **Input** | Alerts to notify; account channel settings; linked users; recipients |
| **Action** | Render messages with the pure template module. Create **in-app** `notifications` (one per linked user). If email is on and severity ≥ warning, create an **email** notification and send via the mailer with up to 3 retries (2 s, 4 s, 8 s). |
| **Output** | `notifications` rows with `status = sent` or `failed`; `job_runs` final status: `succeeded`, `partial` or `failed` |
| **Implemented by** | `jobs/notify.py` (`NotifyJob`) with `repositories/notifications.py`: in-app only until PR-20; one `sent` notification per linked user per alert and severity (the unique key makes a re-run a no-op). `jobs/pipeline.py` (`PipelineJob`) runs ingest → detect → notify under one parent `pipeline` run; detect only scores accounts whose ingest succeeded. |
| **Failure** | Email failure never blocks in-app notifications; final failures are visible in the UI and counted in the run summary |

### Step 8 — Display (read path)
| | |
| --- | --- |
| **Actor** | User in the browser |
| **Action** | Angular calls the API (`/kpis`, `/campaigns/{id}/series`, `/alerts`, …). The API checks the token, loads the user's account scope, queries Postgres (aggregations in SQL), and returns JSON with formatted presentation fields. |
| **Output** | Dashboard, charts, alert list, alert detail |
| **User actions** | Change alert status (FR-11), mute a campaign (FR-21), change settings (FR-16). These write to `alerts`, `alert_events`, `campaign_mutes`, `detection_settings`, `settings_history`. |

---

## 3. Sequence diagrams

### 3.1 Daily pipeline (one account)

```mermaid
sequenceDiagram
    autonumber
    participant SCH as Cloud Scheduler
    participant JOB as Pipeline job
    participant SRC as Source adapter
    participant GA as Google Ads API
    participant DB as PostgreSQL
    participant DET as detect (pure)
    participant MAIL as Email provider

    SCH->>JOB: run anometrics pipeline
    JOB->>DB: insert job_runs (running)
    JOB->>DB: pg_try_advisory_lock(ingest, account)
    JOB->>SRC: fetch_daily_metrics(account, D-3, D-1)
    SRC->>GA: SearchStream (GAQL)
    GA-->>SRC: rows (zero rows omitted)
    SRC-->>JOB: MetricRows
    JOB->>DB: one transaction: upsert metadata + daily_metrics, gap-fill
    JOB->>DB: read series + flagged days + settings
    JOB->>DET: score_campaign(...)
    DET-->>JOB: anomalies, skips, retractions
    JOB->>DB: one transaction: upsert anomalies + alerts
    JOB->>DB: insert notifications (in-app)
    JOB->>MAIL: send email (retry ≤ 3)
    MAIL-->>JOB: accepted / error
    JOB->>DB: update notifications, job_runs (succeeded)
```

### 3.2 User acknowledges an alert

```mermaid
sequenceDiagram
    autonumber
    participant U as User (browser)
    participant FE as Angular app
    participant API as FastAPI
    participant DB as PostgreSQL

    U->>FE: Click "Acknowledge", add note
    FE->>API: PATCH /api/v1/alerts/{id} {status: acknowledged, note}
    API->>API: verify JWT, load account scope
    API->>DB: SELECT alert WHERE id AND account in scope
    alt not in scope
        API-->>FE: 404 problem+json
    else allowed transition
        API->>DB: UPDATE alerts + INSERT alert_events
        API-->>FE: 200 alert
        FE-->>U: status badge updated
    else invalid transition
        API-->>FE: 409 INVALID_STATUS_TRANSITION
    end
```

### 3.3 Access token refresh

```mermaid
sequenceDiagram
    autonumber
    participant FE as Angular app
    participant API as FastAPI
    participant DB as PostgreSQL
    FE->>API: GET /alerts (expired access token)
    API-->>FE: 401
    FE->>API: POST /auth/refresh (HttpOnly cookie)
    API->>DB: find refresh token hash, not revoked, not expired
    API->>DB: revoke old token, store new (rotation)
    API-->>FE: new access token + new cookie
    FE->>API: retry GET /alerts
    API-->>FE: 200
```

---

## 4. Operator and evaluation flows

### 4.1 Backfill
`anometrics backfill --account <id> --from <date> --to <date> [--dry-run]`
1. Ingest the range (same code as step 3–4). Only live sources (Google Ads) can be read again; for dataset accounts the stored rows are re-scored as they are.
2. Re-score every date in the range in date order, so baselines and the "flagged days" exclusion build up exactly as they would have day by day.
3. Record and notify only if `--notify` is passed (default: no notifications for historical dates).
4. `--dry-run` runs everything inside a transaction that is rolled back and prints a diff summary.

### 4.2 Evaluation replay
`anometrics evaluate --manifest data/manifest.yaml --grid default`
1. Create a temporary schema (or database) for the run.
2. For each settings combination in the grid, for each day in the dataset: ingest with `--as-of day`, run detection for that day.
3. Compare stored anomalies with `labels.csv` (matching rules in [dataset-manifest-spec](../data/dataset-manifest-spec.md#7-labels-file-and-matching-rules)).
4. Write metrics to CSV and Markdown; drop the temporary schema.

---

## 5. Data-flow rules (invariants)

These must always be true. Each has a test.

| # | Rule | Enforced by |
| --- | --- | --- |
| DF-1 | **Totals and ratios are never typed or stored**; CTR, CPC, CVR, CPA are always calculated from counts and cost | `v_campaign_daily` view; no ratio columns in `daily_metrics` |
| DF-2 | **Only the ingest step writes `daily_metrics`**; only the detect step writes `anomalies`; only detect/notify write `alerts` and `notifications` (users change alert status only) | Repository methods per module; import-linter |
| DF-3 | **Unknown is not zero**: zero rows are filled only after a successful fetch | Gap-fill guarded by fetch status |
| DF-4 | **A day is never scored against itself or against known anomalies** | Baseline selection excludes target day and flagged days |
| DF-5 | **Every write is idempotent**: same input → same rows | Unique keys + upserts; triple-run test |
| DF-6 | **Nothing is deleted silently**: revised or retracted anomalies keep their history | `status = retracted`; `alert_events` log |
| DF-7 | **Data never leaves the user's scope** | Repository scoping + cross-account tests |
| DF-8 | **The system informs, never acts** on the ad account | Read-only GAQL; no mutate calls exist in code |

---

## 6. Data volume estimates (demo scale)

| Item | Estimate | Note |
| --- | --- | --- |
| Accounts | 3–10 | Demo datasets |
| Campaigns | 10–50 | |
| Days kept | ≤ 400 | NFR-12 |
| `daily_metrics` rows | ≤ 50 × 400 = 20,000 | Tiny for PostgreSQL |
| Metrics scored per day | 50 campaigns × 8 metrics = 400 | Detect job well under a minute |
| Google Ads operations per day | ≈ 2–3 per account (campaign list + metrics stream) | Far below the 15,000/day Test access limit |

## 7. Timing

| Time (Asia/Kolkata) | Event |
| --- | --- |
| 06:30 | Scheduler starts pipeline |
| ~06:31–06:35 | Ingest all accounts |
| ~06:35–06:36 | Detect, record, notify |
| By ~06:40 | Emails delivered; dashboard up to date |

The time is configurable. Accounts in other time zones still use their own "yesterday" (step 2), so one daily run is enough for the demo; per-time-zone schedules are a v2 option.

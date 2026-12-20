# Anometrics — Database Design

> The PostgreSQL schema: entity-relationship diagram, every table with columns, types, keys and constraints, the calculated-metrics view, indexes, delete behaviour, access rules, migrations, retention, and the key queries the API and jobs run.

| Field | Value |
| --- | --- |
| Document | `docs/architecture/database-design.md` |
| Version | 0.1 (draft — supersedes the table list in `02-project-description.md` §5.1) |
| Author | Diya Shrivastava |
| Last updated | 2026-12-17 |
| Database | PostgreSQL 16+ |
| Related | [data-flow](data-flow.md) · [api-design](api-design.md) · [detection-method](../detection/detection-method.md) |

**Markers used:** **(C)** calculated by the application or a view, never typed by a user · **(R)** rendered text produced by templates · **(D)** denormalised copy kept for fast scoped queries.

---

## 1. Design principles

1. **Store facts, calculate ratios.** Only counts and money are stored; CTR, CPC, CVR, CPA and ROAS come from a view (data-flow rule DF-1).
2. **Natural unique keys enforce idempotency.** `(campaign_id, metric_date)`, `(campaign_id, metric_date, metric)`, `(campaign_id, metric_date)` for alerts (NFR-02).
3. **Money in micros** as `BIGINT` (decision D7). Conversions as `NUMERIC(14,4)` because Google Ads reports fractional conversions.
4. **Dates vs timestamps.** `metric_date` is a `DATE` in the account's time zone; every event time is `TIMESTAMPTZ` (UTC).
5. **Nothing silently disappears.** Anomalies and alerts are retracted with a status, and alert changes are logged in `alert_events`.
6. **UUID primary keys** (`gen_random_uuid()`) for every entity exposed in URLs, so IDs reveal nothing about counts.
7. **Enumerations as `TEXT` + `CHECK`** rather than PostgreSQL enum types, so adding a value is a simple migration.

---

## 2. Entity-relationship diagram

```mermaid
erDiagram
    USERS ||--o{ USER_ACCOUNTS : "is linked via"
    ACCOUNTS ||--o{ USER_ACCOUNTS : "is linked via"
    USERS ||--o{ REFRESH_TOKENS : owns
    ACCOUNTS ||--o{ CAMPAIGNS : contains
    ACCOUNTS ||--|| DETECTION_SETTINGS : "configured by"
    ACCOUNTS ||--o{ SETTINGS_HISTORY : "changes logged in"
    CAMPAIGNS ||--o{ DAILY_METRICS : "has one row per day"
    CAMPAIGNS ||--o{ ANOMALIES : "flagged in"
    CAMPAIGNS ||--o{ ALERTS : "alerted in"
    CAMPAIGNS ||--o{ CAMPAIGN_MUTES : "muted by"
    ALERTS ||--o{ ANOMALIES : groups
    ALERTS ||--o{ ALERT_EVENTS : "history in"
    ALERTS ||--o{ NOTIFICATIONS : "delivered as"
    USERS ||--o{ NOTIFICATIONS : receives
    JOB_RUNS ||--o{ JOB_RUNS : "parent of"
    JOB_RUNS ||--o{ DAILY_METRICS : "last wrote"
    JOB_RUNS ||--o{ ANOMALIES : "detected in"

    USERS {
        uuid id PK
        text email UK
        text password_hash
        bool is_admin
        bool is_active
    }
    ACCOUNTS {
        uuid id PK
        text source
        text external_id
        text name
        char currency_code
        text time_zone
    }
    CAMPAIGNS {
        uuid id PK
        uuid account_id FK
        text external_id
        text name
        text status
        date first_active_date
    }
    DAILY_METRICS {
        uuid campaign_id PK,FK
        date metric_date PK
        bigint impressions
        bigint clicks
        bigint cost_micros
        numeric conversions
        bigint conversion_value_micros
        bool is_filled
        int revision
    }
    ANOMALIES {
        uuid id PK
        uuid campaign_id FK
        date metric_date
        text metric
        text direction
        text rule
        numeric z_score
        text severity
        text status
        uuid alert_id FK
    }
    ALERTS {
        uuid id PK
        uuid account_id FK
        uuid campaign_id FK
        date metric_date
        text severity
        text status
        text headline
    }
    NOTIFICATIONS {
        uuid id PK
        uuid alert_id FK
        uuid user_id FK
        text channel
        text status
    }
    JOB_RUNS {
        uuid id PK
        uuid parent_run_id FK
        text job_type
        text status
        uuid account_id FK
    }
```

### 2.1 Relationships and delete behaviour

| Parent → child | Cardinality | On delete | Why |
| --- | --- | --- | --- |
| users → user_accounts | 1 : N | CASCADE | Removing a user removes their links |
| accounts → user_accounts | 1 : N | CASCADE | Removing an account removes links |
| users ↔ accounts (via user_accounts) | N : N | — | Agency users see many accounts; an account can have many users |
| users → refresh_tokens | 1 : N | CASCADE | Tokens are meaningless without the user |
| accounts → campaigns | 1 : N | RESTRICT | Don't lose history by accident; archive accounts with `is_active = false` |
| accounts → detection_settings | 1 : 1 | CASCADE | Settings belong to the account |
| campaigns → daily_metrics | 1 : N | RESTRICT | History is protected |
| campaigns → anomalies / alerts / mutes | 1 : N | RESTRICT | History is protected |
| alerts → anomalies | 1 : N | SET NULL | An anomaly can exist before its alert is created in the same transaction |
| alerts → alert_events / notifications | 1 : N | CASCADE | Only removed together with the alert (retention job) |
| users → notifications | 1 : N | CASCADE | |
| job_runs → job_runs (parent) | 1 : N | CASCADE | Per-account child runs belong to a pipeline run |
| job_runs → daily_metrics / anomalies (`*_run_id`) | 1 : N | SET NULL | Runs are pruned after 90 days; data stays |

---

## 3. Tables

### 3.1 `users`
| Column | Type | Null | Default | Notes |
| --- | --- | --- | --- | --- |
| id | uuid | no | `gen_random_uuid()` | PK |
| email | text | no | | Stored lower-case; unique index on `lower(email)` |
| password_hash | text | no | | argon2id encoded string |
| is_admin | boolean | no | false | Can trigger jobs via API |
| is_active | boolean | no | true | |
| created_at | timestamptz | no | `now()` | |
| last_login_at | timestamptz | yes | | |

### 3.2 `refresh_tokens`
| Column | Type | Null | Notes |
| --- | --- | --- | --- |
| id | uuid | no | PK |
| user_id | uuid | no | FK users, CASCADE |
| token_hash | text | no | SHA-256 of the token; **unique**. The raw token is never stored |
| family_id | uuid | no | Same for all rotations of one login; reuse of a revoked token revokes the whole family |
| expires_at | timestamptz | no | created + 7 days |
| revoked_at | timestamptz | yes | |
| created_at | timestamptz | no | |

### 3.3 `login_attempts`
| Column | Type | Notes |
| --- | --- | --- |
| id | bigint identity | PK |
| email | text | Lower-cased; recorded even for unknown emails |
| succeeded | boolean | |
| attempted_at | timestamptz | Index `(email, attempted_at DESC)`; used for the 5-in-10-minutes lockout (FR-15) |

### 3.4 `accounts`
| Column | Type | Null | Notes |
| --- | --- | --- | --- |
| id | uuid | no | PK |
| source | text | no | `CHECK (source IN ('google_ads','dataset'))` |
| external_id | text | no | Google Ads customer ID (10 digits, no dashes) or dataset account code |
| name | text | no | Synced (FR-23) |
| currency_code | char(3) | no | ISO 4217, e.g. `INR` |
| time_zone | text | no | IANA name, e.g. `Asia/Kolkata`; checked against `pg_timezone_names` in the application |
| dataset_id | text | yes | Manifest `dataset_id` when `source = 'dataset'` |
| is_active | boolean | no | Inactive accounts are skipped by the pipeline |
| created_at, updated_at | timestamptz | no | |
| | | | **Unique** `(source, external_id)` |

### 3.5 `user_accounts`
| Column | Type | Notes |
| --- | --- | --- |
| user_id | uuid | FK users CASCADE |
| account_id | uuid | FK accounts CASCADE |
| created_at | timestamptz | |
| | | **PK** `(user_id, account_id)`; index on `account_id` for "who to notify" |

### 3.6 `campaigns`
| Column | Type | Null | Notes |
| --- | --- | --- | --- |
| id | uuid | no | PK |
| account_id | uuid | no | FK accounts RESTRICT |
| external_id | text | no | Google Ads campaign ID or dataset campaign code |
| name | text | no | Synced |
| status | text | no | `CHECK (status IN ('ENABLED','PAUSED','REMOVED','UNKNOWN'))` |
| status_changed_on | date | yes | Account-local date the status last changed (used to stop gap-filling and scoring) |
| channel_type | text | yes | e.g. `SEARCH`, `DISPLAY`, `PERFORMANCE_MAX` (informational) |
| first_active_date | date | yes | **(C)** first date with any non-zero metric; gap-filling never goes earlier |
| created_at, updated_at | timestamptz | no | |
| | | | **Unique** `(account_id, external_id)` |

### 3.7 `daily_metrics`
| Column | Type | Null | Notes |
| --- | --- | --- | --- |
| campaign_id | uuid | no | FK campaigns RESTRICT |
| metric_date | date | no | Account-local day |
| impressions | bigint | no | `CHECK (impressions >= 0)` |
| clicks | bigint | no | `CHECK (clicks >= 0)` |
| cost_micros | bigint | no | `CHECK (cost_micros >= 0)` |
| conversions | numeric(14,4) | no | `CHECK (conversions >= 0)`; fractional allowed |
| conversion_value_micros | bigint | no | `CHECK (conversion_value_micros >= 0)` |
| is_filled | boolean | no | true when inserted by gap-filling (FR-17) |
| revision | integer | no | 0 on insert; +1 each time a re-fetch changes a value (FR-05) |
| last_run_id | uuid | yes | FK job_runs SET NULL |
| ingested_at | timestamptz | no | First insert |
| updated_at | timestamptz | no | Last change |
| | | | **PK** `(campaign_id, metric_date)` |

Upsert used by ingest (simplified):

```sql
INSERT INTO daily_metrics AS d
  (campaign_id, metric_date, impressions, clicks, cost_micros,
   conversions, conversion_value_micros, is_filled, revision,
   last_run_id, ingested_at, updated_at)
VALUES (:campaign_id, :metric_date, :impressions, :clicks, :cost_micros,
        :conversions, :conversion_value_micros, false, 0,
        :run_id, now(), now())
ON CONFLICT (campaign_id, metric_date) DO UPDATE
SET impressions             = EXCLUDED.impressions,
    clicks                  = EXCLUDED.clicks,
    cost_micros             = EXCLUDED.cost_micros,
    conversions             = EXCLUDED.conversions,
    conversion_value_micros = EXCLUDED.conversion_value_micros,
    is_filled               = false,
    revision                = d.revision + 1,
    last_run_id             = EXCLUDED.last_run_id,
    updated_at              = now()
WHERE (d.impressions, d.clicks, d.cost_micros, d.conversions, d.conversion_value_micros)
      IS DISTINCT FROM
      (EXCLUDED.impressions, EXCLUDED.clicks, EXCLUDED.cost_micros,
       EXCLUDED.conversions, EXCLUDED.conversion_value_micros)
RETURNING campaign_id, metric_date, revision;
```

The `WHERE … IS DISTINCT FROM` clause makes unchanged rows a no-op, so a re-run does not bump `revision` (NFR-02). Rows returned are the **dirty dates** passed to detection.

### 3.8 `detection_settings`
| Column | Type | Default | Constraint |
| --- | --- | --- | --- |
| account_id | uuid | | PK, FK accounts CASCADE |
| method | text | `'zscore'` | `IN ('zscore','mad')` |
| window_days | smallint | 14 | 7–56 |
| threshold | numeric(3,1) | 3.0 | 2.0–5.0 |
| min_history_days | smallint | 7 | 5–window_days |
| lookback_days | smallint | 3 | 1–14 |
| conversion_lag_days | smallint | 2 | 0–7 |
| min_impressions_ctr | integer | 500 | ≥ 0 |
| min_clicks_cpc | integer | 20 | ≥ 0 |
| min_clicks_cvr | integer | 30 | ≥ 0 |
| min_conversions | numeric(8,2) | 2 | ≥ 0 |
| min_cost_micros | bigint | 1,000,000 | ≥ 0 (1 currency unit) |
| zero_conv_min_baseline | numeric(8,2) | 3 | ≥ 0 |
| zero_conv_min_click_share | numeric(3,2) | 0.50 | 0–1 |
| in_app_enabled | boolean | true | |
| email_enabled | boolean | true | |
| email_min_severity | text | `'warning'` | `IN ('info','warning','critical')` |
| email_recipients | text[] | `{}` | Each validated as an email in the application. **Email goes only to the addresses in `email_recipients`; users linked to the account get in-app notifications only. An empty list means no email.** |
| updated_by | uuid | | FK users SET NULL |
| updated_at | timestamptz | `now()` | |

A row is created with defaults whenever an account is created.

### 3.9 `settings_history`
| Column | Type | Notes |
| --- | --- | --- |
| id | bigint identity | PK |
| account_id | uuid | FK accounts CASCADE |
| field | text | Column name changed |
| old_value, new_value | jsonb | |
| changed_by | uuid | FK users SET NULL |
| changed_at | timestamptz | |

### 3.10 `anomalies`
| Column | Type | Null | Notes |
| --- | --- | --- | --- |
| id | uuid | no | PK |
| campaign_id | uuid | no | FK campaigns RESTRICT |
| metric_date | date | no | |
| metric | text | no | `IN ('cost','clicks','impressions','ctr','cpc','conversions','cvr','cpa')` |
| direction | text | no | `IN ('spike','drop')` |
| rule | text | no | `IN ('zscore','mad','zero_conversion')` |
| method | text | no | Baseline method used (`zscore`/`mad`) |
| observed | numeric | no | **(C)** value on the day |
| baseline | numeric | no | **(C)** mean or median |
| spread | numeric | no | **(C)** σ or MAD before floor |
| spread_effective | numeric | no | **(C)** after floor |
| z_score | numeric | no | **(C)** |
| ratio | numeric | yes | **(C)** observed ÷ baseline; null when baseline = 0 |
| threshold | numeric(3,1) | no | Threshold in force |
| window_start, window_end | date | no | First and last baseline day used |
| baseline_days | smallint | no | Number of clean days used |
| severity | text | no | `IN ('info','warning','critical')` |
| status | text | no | `IN ('active','retracted')`, default `active` |
| alert_id | uuid | yes | FK alerts SET NULL |
| detect_run_id | uuid | yes | FK job_runs SET NULL |
| created_at, updated_at | timestamptz | no | |
| | | | **Unique** `(campaign_id, metric_date, metric)` |

### 3.11 `alerts`
| Column | Type | Null | Notes |
| --- | --- | --- | --- |
| id | uuid | no | PK |
| account_id | uuid | no | **(D)** FK accounts; copied from campaign for fast scoped list queries |
| campaign_id | uuid | no | FK campaigns RESTRICT |
| metric_date | date | no | |
| severity | text | no | **(C)** max of active anomalies |
| headline_metric | text | no | **(C)** metric of the most severe anomaly |
| headline | text | no | **(R)** e.g. "Spend is 3.2× the 14-day average for Campaign X (₹12,400 vs ₹3,880) on 16 Dec 2026." |
| what_to_check | text | no | **(R)** |
| status | text | no | `IN ('open','acknowledged','dismissed','false_positive','retracted')`, default `open` |
| status_note | text | yes | Free text from the user |
| status_changed_by | uuid | yes | FK users SET NULL |
| status_changed_at | timestamptz | yes | |
| is_muted | boolean | no | true if created while the campaign was muted |
| created_at, updated_at | timestamptz | no | |
| | | | **Unique** `(campaign_id, metric_date)` |

Allowed status transitions (enforced in `AlertService`, FR-11): `open → acknowledged | dismissed | false_positive`; `acknowledged → dismissed | false_positive`; any → `retracted` (system only).

### 3.12 `alert_events`
| Column | Type | Notes |
| --- | --- | --- |
| id | bigint identity | PK |
| alert_id | uuid | FK alerts CASCADE |
| event_type | text | `IN ('created','anomaly_added','severity_increased','status_changed','retracted','muted')` |
| from_value, to_value | text | e.g. statuses or severities |
| user_id | uuid | FK users SET NULL; null for system events |
| note | text | |
| created_at | timestamptz | |

### 3.13 `notifications`
| Column | Type | Null | Notes |
| --- | --- | --- | --- |
| id | uuid | no | PK |
| alert_id | uuid | no | FK alerts CASCADE |
| user_id | uuid | yes | FK users CASCADE; set for in-app; null for email to a recipient address |
| channel | text | no | `IN ('in_app','email')` |
| recipient | text | no | User ID (as text) for in-app, email address for email |
| alert_severity | text | no | Severity at the time of notifying |
| status | text | no | `IN ('pending','sent','failed','skipped_muted')` |
| attempts | smallint | no | Email send attempts |
| last_error | text | yes | |
| sent_at | timestamptz | yes | |
| read_at | timestamptz | yes | In-app only (FR-24) |
| created_at | timestamptz | no | |
| | | | **Unique** `(alert_id, channel, recipient, alert_severity)` — re-running notify for an unchanged alert cannot create a second notification |

### 3.14 `campaign_mutes`
| Column | Type | Notes |
| --- | --- | --- |
| id | uuid | PK |
| campaign_id | uuid | FK campaigns RESTRICT |
| muted_by | uuid | FK users SET NULL |
| starts_at, ends_at | timestamptz | `CHECK (ends_at > starts_at)`; durations 1, 3, 7 or 14 days |
| reason | text | Optional |
| created_at | timestamptz | |

### 3.15 `job_runs`
| Column | Type | Null | Notes |
| --- | --- | --- | --- |
| id | uuid | no | PK; this is the **run ID** in logs |
| parent_run_id | uuid | yes | FK job_runs CASCADE; per-account child runs point to the pipeline run |
| job_type | text | no | `IN ('pipeline','ingest','detect','notify','backfill','evaluate')` |
| trigger | text | no | `IN ('schedule','manual','api')` |
| source | text | yes | `google_ads` / `dataset` |
| account_id | uuid | yes | FK accounts SET NULL; null for the parent pipeline row |
| range_start, range_end | date | yes | |
| status | text | no | `IN ('running','succeeded','partial','failed','skipped_locked')` |
| started_at | timestamptz | no | |
| finished_at | timestamptz | yes | |
| rows_read, rows_upserted, rows_filled | integer | no | default 0 |
| anomalies_created, anomalies_retracted, alerts_created | integer | no | default 0 |
| notifications_sent, notifications_failed | integer | no | default 0 |
| error_code | text | yes | e.g. `AUTH_FAILED`, `QUOTA_EXHAUSTED`, `CHECKSUM_MISMATCH` |
| error_message | text | yes | Human-readable; never contains secrets |
| details | jsonb | yes | e.g. skipped metrics by reason |

---

## 4. Calculated-metrics view

```sql
CREATE VIEW v_campaign_daily AS
SELECT
  d.campaign_id,
  c.account_id,
  d.metric_date,
  d.impressions,
  d.clicks,
  d.cost_micros,
  d.cost_micros / 1e6                                         AS cost,
  d.conversions,
  d.conversion_value_micros / 1e6                             AS conversion_value,
  d.is_filled,
  d.clicks::numeric        / NULLIF(d.impressions, 0)         AS ctr,
  (d.cost_micros / 1e6)    / NULLIF(d.clicks, 0)              AS cpc,
  d.conversions            / NULLIF(d.clicks, 0)              AS cvr,
  (d.cost_micros / 1e6)    / NULLIF(d.conversions, 0)         AS cpa,
  (d.conversion_value_micros::numeric) / NULLIF(d.cost_micros, 0) AS roas
FROM daily_metrics d
JOIN campaigns c ON c.id = d.campaign_id;
```

All ratio columns are **(C)**. Division by zero returns `NULL`, which detection treats as "not defined for this day" and the UI shows as "—".

---

## 5. Indexes

| Table | Index | Supports |
| --- | --- | --- |
| daily_metrics | PK `(campaign_id, metric_date)` | Series reads, upserts |
| campaigns | `(account_id)` | KPI aggregation per account |
| anomalies | unique `(campaign_id, metric_date, metric)`; `(alert_id)` | Dedupe; alert detail |
| anomalies | partial `(campaign_id, metric, metric_date) WHERE status = 'active'` | "Flagged days" exclusion in baselines |
| alerts | unique `(campaign_id, metric_date)` | Grouping |
| alerts | `(account_id, status, metric_date DESC)` | Alert list default view |
| alerts | `(account_id, severity, metric_date DESC)` | Sort by severity |
| notifications | partial `(user_id) WHERE channel = 'in_app' AND read_at IS NULL` | Unread count |
| campaign_mutes | `(campaign_id, ends_at)` | "Is muted now?" |
| job_runs | `(job_type, started_at DESC)`; `(account_id, started_at DESC)` | Jobs page, stale-data check |
| login_attempts | `(email, attempted_at DESC)` | Lockout check |
| refresh_tokens | unique `(token_hash)`; `(family_id)` | Refresh, family revocation |

---

## 6. Key queries

### 6.1 KPI cards with previous period (FR-12)

```sql
WITH bounds AS (
  SELECT :start::date AS cur_start, :end::date AS cur_end,
         (:start::date - (:end::date - :start::date + 1)) AS prev_start,
         (:start::date - 1) AS prev_end
),
agg AS (
  SELECT
    CASE WHEN v.metric_date BETWEEN b.cur_start AND b.cur_end THEN 'current' ELSE 'previous' END AS period,
    SUM(v.cost_micros) AS cost_micros,
    SUM(v.clicks)      AS clicks,
    SUM(v.impressions) AS impressions,
    SUM(v.conversions) AS conversions
  FROM v_campaign_daily v CROSS JOIN bounds b
  WHERE v.account_id = :account_id            -- scope already checked
    AND v.metric_date BETWEEN b.prev_start AND b.cur_end
  GROUP BY 1
)
SELECT period, cost_micros, clicks, impressions, conversions,
       cost_micros / 1e6 / NULLIF(conversions, 0) AS cpa,
       clicks::numeric / NULLIF(impressions, 0)   AS ctr
FROM agg;
```

Ratios come from **sums**, never from averaging daily ratios (AC-20.3).

### 6.2 Series and flagged days for detection (FR-07)

```sql
SELECT v.metric_date, v.impressions, v.clicks, v.cost, v.conversions,
       v.ctr, v.cpc, v.cvr, v.cpa, v.is_filled
FROM v_campaign_daily v
WHERE v.campaign_id = :campaign_id
  AND v.metric_date BETWEEN :target_date - (2 * :window_days) AND :target_date
ORDER BY v.metric_date;

SELECT metric, metric_date
FROM anomalies
WHERE campaign_id = :campaign_id
  AND status = 'active'
  AND metric_date BETWEEN :target_date - (2 * :window_days) AND :target_date - 1;
```

The Python `detect` library receives both result sets as plain lists; it does the window selection and maths.

### 6.3 Alert list (FR-14)

```sql
SELECT a.id, a.metric_date, a.severity, a.status, a.headline,
       c.name AS campaign_name, acc.name AS account_name
FROM alerts a
JOIN campaigns c  ON c.id = a.campaign_id
JOIN accounts acc ON acc.id = a.account_id
WHERE a.account_id = ANY(:scoped_account_ids)
  AND (:status   IS NULL OR a.status   = :status)
  AND (:severity IS NULL OR a.severity = :severity)
  AND (:from     IS NULL OR a.metric_date >= :from)
  AND (:to       IS NULL OR a.metric_date <= :to)
ORDER BY
  CASE WHEN :sort = 'severity'
       THEN CASE a.severity WHEN 'critical' THEN 0 WHEN 'warning' THEN 1 ELSE 2 END END,
  a.metric_date DESC, a.created_at DESC
LIMIT :limit OFFSET :offset;
```

### 6.4 Stale-data check (FR-20)

```sql
SELECT max(finished_at) AS last_success
FROM job_runs
WHERE job_type IN ('pipeline','ingest') AND status = 'succeeded';
-- banner if last_success < now() - interval '26 hours' or the latest run failed
```

### 6.5 Job lock

```sql
SELECT pg_try_advisory_lock(hashtextextended('ingest:' || :account_id, 0));
-- ... work ...
SELECT pg_advisory_unlock(hashtextextended('ingest:' || :account_id, 0));
```

---

## 7. Access and security

| Rule | How it is enforced |
| --- | --- |
| A user sees only linked accounts | Every repository method takes `scoped_account_ids` from the request dependency and filters on it; cross-account integration suite (NFR-04) |
| Not-found and not-allowed look the same | Scoped queries return no row → API 404 |
| Application DB role has no DDL rights | Two roles: `anometrics_migrator` (owns schema, used only by Alembic in CI/CD) and `anometrics_app` (SELECT/INSERT/UPDATE/DELETE on tables, no DDL) |
| Secrets never in the database | OAuth tokens and API keys live in Secret Manager / env only |
| No personal data of ad viewers | Schema only holds aggregates (NFR-16) |
| Passwords and refresh tokens | Stored only as argon2id hash / SHA-256 hash |

Row-level security (RLS) is **not** used in v1: scoping in one repository layer is simpler to test and the API is the only client. RLS is noted as a v2 hardening option (decision log).

---

## 8. Migrations

- **Alembic** with one revision per PR that changes the schema; revision IDs are human-readable (`20270105_0003_add_campaign_mutes`).
- Migrations run as a **separate step** in the deploy workflow before the new API revision receives traffic; the app never auto-migrates in the cloud.
- Every migration has a tested `downgrade`, except data-destroying ones, which must be marked and reviewed.
- Seed data (demo users, demo accounts) comes from CLI commands, not migrations.

Revision files (PR-04 and PR-10, in `backend/anometrics/db/migrations/versions/`): `20270101_0001_users_auth` (users, refresh_tokens, login_attempts) → `20270101_0002_accounts_settings` (accounts, user_accounts, detection_settings, settings_history) → `20270101_0003_campaigns_metrics` (campaigns, daily_metrics, `v_campaign_daily`) → `20270101_0004_job_runs` (job_runs and the FK `daily_metrics.last_run_id`) → `20270115_0005_alerts` (PR-10: alerts, anomalies, alert_events, notifications, campaign_mutes and their partial indexes; models in `db/models/alerts.py`).

Initial revision order: `users, refresh_tokens, login_attempts` → `accounts, user_accounts, detection_settings, settings_history` → `campaigns, daily_metrics, v_campaign_daily` → `job_runs` → `alerts, anomalies, alert_events, notifications` → `campaign_mutes`.

## 9. Retention (NFR-12)

A weekly maintenance step: `anometrics retention run [--as-of DATE] [--dry-run]`, also run as a `retention` child of the pipeline run on Sundays. Age is the only test, counted back from the run's `as_of` date (default today, UTC); timestamp columns use 00:00 UTC of that day. All deletes run in one transaction, so a failure changes nothing. The run is recorded in `job_runs` (`job_type = 'retention'`, counts in `details`; migration `20270301_0006_job_type_retention` adds the value to the CHECK).

| Data | Deleted when | Also removed |
| --- | --- | --- |
| `daily_metrics` | `metric_date` more than 400 days before `as_of` | |
| `alerts` | `metric_date` more than 730 days before `as_of`, whatever their status (an old open alert is deleted too) | their `alert_events` and `notifications` (cascade) and the anomalies attached to them |
| `anomalies` with no alert | `metric_date` more than 730 days before `as_of` | |
| `job_runs` | `started_at` more than 90 days before `as_of` | child runs (cascade); `daily_metrics.last_run_id` and `anomalies.detect_run_id` become NULL |
| `login_attempts` | `attempted_at` more than 30 days before `as_of` | |
| `refresh_tokens` | `expires_at` more than 30 days before `as_of` | |

Never deleted: users, accounts, campaigns, settings and their history, campaign mutes, and anything newer than the windows above. The run record of the retention run itself is kept.

**Dry run.** `--dry-run` runs the same deletes inside a transaction, prints how many rows each table would lose, then rolls back. It writes no `job_runs` row.

## 10. Sizing (demo)

≈ 20,000 `daily_metrics` rows, a few thousand anomalies at most, a few MB in total. No partitioning is needed; the design leaves room for monthly partitioning of `daily_metrics` by `metric_date` if the data ever grows by orders of magnitude.

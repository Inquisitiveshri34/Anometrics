# Anometrics — API Design

> The REST API between the Angular frontend and the FastAPI backend: conventions, authentication, error format, pagination, every endpoint with parameters and example payloads, status codes, versioning and security controls. The authoritative machine-readable contract is the OpenAPI document FastAPI generates (`/api/v1/openapi.json`); this document explains the design behind it.

| Field | Value |
| --- | --- |
| Document | `docs/architecture/api-design.md` |
| Version | 0.1 (draft) |
| Author | Diya Shrivastava |
| Last updated | 2026-12-17 |
| Related | [architecture](architecture.md) · [database-design](database-design.md) · [functional-requirements](../requirements/functional-requirements.md) |

---

## 1. Conventions

| Topic | Convention |
| --- | --- |
| Base path | `/api/v1` |
| Format | JSON (`application/json`); errors as `application/problem+json` |
| Naming | Paths in kebab-case plural nouns (`/alerts`, `/job-runs`); JSON fields in `snake_case` |
| IDs | UUID strings |
| Dates | `metric_date` and range params as `YYYY-MM-DD` (account-local days); timestamps as ISO 8601 UTC (`2026-12-17T01:05:12Z`) |
| Money | Returned twice: raw number in currency units (`"cost": 12400.0`) and a formatted string (`"cost_display": "₹12,400"`). Micros never leave the backend. The raw number is rounded to the currency's minor unit (2 decimals for INR, 0 for JPY, 3 for KWD; half-up, like the display string), so sums and differences never show float noise such as `-18631.460000000006` |
| Ratios | Decimals (`"ctr": 0.0412`), plus `_display` strings (`"4.12%"`); `null` when undefined (division by zero) |
| Nulls | Fields are always present; unknown values are `null`, never omitted |
| Methods | `GET` read, `POST` create/action, `PATCH` partial update, `PUT` full replace (settings), `DELETE` remove (mutes) |
| Idempotency | `GET`, `PUT`, `DELETE` idempotent; `PATCH /alerts/{id}` idempotent for the same target status |
| Versioning | Path version `v1`. Breaking changes → `v2`; additive changes (new fields, new endpoints) allowed in `v1` |

## 2. Authentication

| Item | Design |
| --- | --- |
| Login | `POST /auth/login` with email + password |
| Access token | JWT (HS256, key from Secret Manager), 15 min, claims `sub` (user ID), `iat`, `exp`, `jti`, `adm` (is_admin). Sent as `Authorization: Bearer <token>`. Kept **in memory** by the frontend (not localStorage) |
| Refresh token | Opaque random 256-bit value in cookie `am_refresh`: `HttpOnly; Secure; SameSite=Strict; Path=/api/v1/auth`. 7 days. **Rotated** on every refresh; reuse of an old token revokes the whole token family |
| CSRF | Refresh and logout accept only the cookie **and** require header `X-Requested-With: anometrics` (blocks cross-site form posts); `SameSite=Strict` is the main defence |
| Lockout | 5 failed logins for an email in 10 minutes → 429 for 10 minutes |
| Public endpoints | `/auth/login`, `/auth/refresh`, `/auth/logout`, `/health`, `/ready` |
| Admin endpoints | `/admin/*` require `adm = true` |

**Implementation notes (PR-17).** Passwords are hashed with argon2id. Refresh tokens are stored as SHA-256 hashes with a `family_id`; a refresh revokes the presented token and inserts its successor in the same family, and presenting a revoked token revokes the whole family (401). Logout revokes the family of the presented cookie and clears it (204, also without a cookie). `/auth/refresh` and `/auth/logout` without `X-Requested-With: anometrics` return 403 `CSRF_CHECK_FAILED`. The lockout counts failed attempts per email (known or not) in the last 10 minutes, and a successful login resets the count; attempts made while locked are not recorded, so the lock ends 10 minutes after the fifth failure. Login failures use one message, `INVALID_CREDENTIALS` ("Email or password is incorrect"), for unknown email and wrong password. The cookie is `Secure` only when `ANOMETRICS_ENV=cloud`; `JWT_SIGNING_KEY` is required there, while `local` and `ci` fall back to a fixed development key. A token whose user was deactivated is rejected with 401 even before it expires. `GET /me` returns `{id, email, is_admin, accounts: [{id, name}]}`.

## 3. Authorisation (account scope)

Every request with a valid token gets a dependency-injected `Scope` = the set of account IDs linked to the user. All data endpoints filter by it. Requesting anything outside the scope returns **404 Not Found** (never 403), so other accounts' IDs are not confirmed to exist (FR-15 rule 4, NFR-04). The scope is read from `user_accounts` on every request (never cached in the token), so a new link applies immediately; inactive accounts are excluded. Users are created and linked with the CLI (`anometrics users add`, `users link`).

## 4. Errors

All errors use **RFC 9457 Problem Details**:

```json
{
  "type": "https://anometrics.example/problems/invalid-status-transition",
  "title": "Invalid status change",
  "status": 409,
  "detail": "An alert that is 'dismissed' cannot be changed to 'open'.",
  "instance": "/api/v1/alerts/5d2b…",
  "code": "INVALID_STATUS_TRANSITION",
  "request_id": "req_01JF…",
  "errors": null
}
```

Validation errors (422) fill `errors` with field-level messages:

```json
{
  "type": "https://anometrics.example/problems/validation",
  "title": "Some fields are not valid",
  "status": 422,
  "code": "VALIDATION_FAILED",
  "errors": [
    { "field": "threshold", "message": "Threshold must be between 2.0 and 5.0" }
  ],
  "request_id": "req_01JF…"
}
```

| Status | Used for | `code` examples |
| --- | --- | --- |
| 400 | Malformed JSON request body | `BAD_REQUEST` |
| 401 | Missing/expired/invalid token; bad refresh token | `UNAUTHENTICATED`, `TOKEN_EXPIRED` |
| 403 | Logged in but not admin on `/admin/*` | `FORBIDDEN` |
| 404 | Not found **or** outside scope | `NOT_FOUND` |
| 409 | State conflict | `INVALID_STATUS_TRANSITION`, `JOB_ALREADY_RUNNING` |
| 422 | Field validation, including bad query or path parameters (e.g. a malformed date or UUID) | `VALIDATION_FAILED` |
| 429 | Login lockout | `TOO_MANY_ATTEMPTS` |
| 500 | Unexpected error (details only in logs) | `INTERNAL_ERROR` |
| 503 | Database unavailable (`/ready`) | `NOT_READY` |

The `title` and `detail` are written for users (they appear in UI toasts); stack traces never leave the server.

## 5. Pagination, filtering, sorting

- **Offset pagination** (`page`, `page_size`; default 25, max 100) for alert and job lists, because users jump to page numbers and data volumes are small.
- Response envelope for lists:

```json
{
  "items": [ … ],
  "page": 1,
  "page_size": 25,
  "total": 60
}
```

- Filters are query parameters; multi-value filters repeat the parameter (`?severity=critical&severity=warning`).
- `sort` accepts one field, `-` prefix for descending (`sort=-metric_date`, `sort=severity`).

---

## 6. Endpoints

### 6.1 Summary

| Method | Path | Purpose | FR | Auth |
| --- | --- | --- | --- | --- |
| POST | `/auth/login` | Log in | FR-15 | Public |
| POST | `/auth/refresh` | New access token (rotates cookie) | FR-15 | Cookie |
| POST | `/auth/logout` | Revoke refresh token | FR-15 | Cookie |
| GET | `/me` | Current user + linked accounts | FR-15 | User |
| GET | `/accounts` | Linked accounts with summary | FR-15 | User |
| GET | `/accounts/{account_id}` | One account | FR-15 | User |
| GET | `/accounts/{account_id}/kpis` | KPI cards with previous period | FR-12 | User |
| GET | `/accounts/{account_id}/campaigns` | Campaign table with period totals and open alert counts | FR-12 | User |
| GET | `/campaigns/{campaign_id}` | Campaign details | FR-13 | User |
| GET | `/campaigns/{campaign_id}/series` | Daily series + baseline band for one metric | FR-13 | User |
| GET | `/alerts` | Alert list with filters | FR-14 | User |
| GET | `/alerts/{alert_id}` | Alert detail with anomalies and events | FR-09 | User |
| PATCH | `/alerts/{alert_id}` | Change status / add note | FR-11 | User |
| POST | `/alerts/bulk-status` | Change status of many alerts | FR-11 | User |
| GET | `/notifications` | In-app notifications | FR-24 | User |
| GET | `/notifications/unread-count` | Badge count | FR-24 | User |
| POST | `/notifications/{id}/read` | Mark read | FR-24 | User |
| POST | `/campaigns/{campaign_id}/mutes` | Mute campaign | FR-21 | User |
| DELETE | `/campaigns/{campaign_id}/mutes/{mute_id}` | End mute early | FR-21 | User |
| GET | `/accounts/{account_id}/settings` | Detection & alert settings | FR-16 | User |
| PUT | `/accounts/{account_id}/settings` | Replace settings | FR-16 | User |
| GET | `/accounts/{account_id}/settings/history` | Settings change log | FR-16 | User |
| GET | `/job-runs` | Recent job runs | FR-20 | User |
| GET | `/job-runs/{run_id}` | One run with child runs | FR-20 | User |
| GET | `/status` | Stale-data banner info | FR-20 | User |
| POST | `/admin/jobs/pipeline` | Trigger pipeline | FR-22 | Admin |
| POST | `/admin/jobs/backfill` | Trigger backfill (supports dry run) | FR-22 | Admin |
| GET | `/health` | Liveness | NFR-09 | Public |
| GET | `/ready` | Readiness (DB check) | NFR-09 | Public |

### 6.2 Auth

**`POST /auth/login`**

Request:
```json
{ "email": "meera@example.com", "password": "••••••••••" }
```
Response `200` (+ `Set-Cookie: am_refresh=…`):
```json
{
  "access_token": "eyJhbGciOi…",
  "token_type": "Bearer",
  "expires_in": 900,
  "user": { "id": "a1f…", "email": "meera@example.com", "is_admin": false }
}
```
Errors: `401` (same message for unknown email and wrong password), `429`.

**`POST /auth/refresh`** → `200` same body as login, rotated cookie; `401` if missing, expired, revoked or reused.
**`POST /auth/logout`** → `204`; cookie cleared.

### 6.3 Accounts and KPIs

**`GET /accounts`**
```json
{
  "items": [
    {
      "id": "7c0…",
      "name": "Décor Store",
      "source": "dataset",
      "currency_code": "INR",
      "time_zone": "Asia/Kolkata",
      "open_alerts": { "critical": 1, "warning": 2, "info": 0 },
      "last_data_date": "2026-12-16"
    }
  ],
  "page": 1, "page_size": 25, "total": 1
}
```

**`GET /accounts/{account_id}/kpis?from=2026-12-10&to=2026-12-16`**
```json
{
  "account_id": "7c0…",
  "period": { "from": "2026-12-10", "to": "2026-12-16" },
  "previous_period": { "from": "2026-12-03", "to": "2026-12-09" },
  "kpis": [
    { "key": "cost", "label": "Spend", "value": 41230.0, "value_display": "₹41,230",
      "previous": 27150.0, "change_abs": 14080.0, "change_pct": 0.5186,
      "change_display": "+51.9%", "direction": "up", "is_good": false },
    { "key": "clicks", "label": "Clicks", "value": 2950, "value_display": "2,950",
      "previous": 2810, "change_abs": 140, "change_pct": 0.0498,
      "change_display": "+5.0%", "direction": "up", "is_good": true },
    { "key": "conversions", "label": "Conversions", "value": 61.0, "value_display": "61",
      "previous": 84.0, "change_abs": -23.0, "change_pct": -0.2738,
      "change_display": "−27.4%", "direction": "down", "is_good": false },
    { "key": "cpa", "label": "Cost per conversion", "value": 675.9, "value_display": "₹676",
      "previous": 323.2, "change_abs": 352.7, "change_pct": 1.0913,
      "change_display": "+109.1%", "direction": "up", "is_good": false }
  ]
}
```
(Example values are illustrative.) `from`/`to` default to the last 7 complete days in the account's time zone. `is_good` lets the UI colour changes correctly (higher CPA is bad, higher clicks is good).

**`GET /accounts/{account_id}/campaigns?from=…&to=…&status=ENABLED`** → paginated envelope (§5) of campaigns, highest spend first, with period totals. `from`/`to` default like the KPIs; `status` is one of `ENABLED`, `PAUSED`, `REMOVED`, `UNKNOWN`. Campaigns with no data in the period are listed with zero totals.

```json
{
  "id": "c9e…", "name": "Search - Brand", "status": "ENABLED",
  "cost": 12400.0, "cost_display": "₹12,400",
  "clicks": 980, "conversions": 21.0,
  "cpa": 590.5, "cpa_display": "₹591",
  "open_alerts": { "critical": 1, "warning": 0, "info": 0 },
  "muted_until": null
}
```

`cpa` is `null` (display `"—"`) without conversions. `open_alerts` counts the campaign's alerts with status `open`, by severity, like the account-level field. `muted_until` is the end of the campaign's active mute, or `null`.

**`GET /campaigns/{campaign_id}`** → `id, account_id, account_name, name, status, channel_type, first_active_date, currency_code, time_zone, open_alerts, muted_until, muted_mute_id` (`muted_mute_id` is the id of the active mute, so the page can end it; `null` when not muted).

**Ranges and implementation notes (PR-11).** `from`/`to` are `YYYY-MM-DD`; a bad date, `from` after `to`, or a range over 400 days is a `422 VALIDATION_FAILED` (bad query or path parameters are always `422`; `400` is only for a malformed JSON body). A missing `to` is the last complete day in the account's time zone, a missing `from` is 7 days earlier (90 for series). KPI sums are taken in SQL and ratios come from the sums; a period with no rows at all gives `value: null` / `"—"` rather than zero. `change_pct` is `null` when the previous value is `0` or `null`. `is_good` is true when the change is zero or unknown, or points the good way (more clicks, conversions and CTR; less spend and CPA).

### 6.4 Campaign series

**`GET /campaigns/{campaign_id}/series?metric=cost&from=2026-10-01&to=2026-12-16`**

```json
{
  "campaign_id": "c9e…",
  "metric": "cost",
  "unit": "currency",
  "currency_code": "INR",
  "settings": { "method": "zscore", "window_days": 14, "threshold": 3.0 },
  "points": [
    {
      "date": "2026-12-15",
      "value": 3720.0,
      "is_filled": false,
      "baseline": 3865.4,
      "band_low": 2605.4,
      "band_high": 5125.4,
      "anomaly": null
    },
    {
      "date": "2026-12-16",
      "value": 12400.0,
      "is_filled": false,
      "baseline": 3880.0,
      "band_low": 2620.0,
      "band_high": 5140.0,
      "anomaly": { "alert_id": "5d2b…", "severity": "critical", "direction": "spike", "z_score": 20.29 }
    }
  ]
}
```

`metric` ∈ `cost, clicks, impressions, ctr, cpc, conversions, cvr, cpa` (anything else is `422`). `unit` is `currency` (cost, cpc, cpa), `ratio` (ctr, cvr) or `count`. Days with no stored data are left out; `anomaly` is the **active** anomaly of that metric on that day (retracted ones are not shown), and `band_low`/`band_high` are `baseline ∓ threshold × spread_effective` without clamping at zero. Baseline and band are computed with the **same** `detect` library the job uses (so the chart and alerts always agree), using the account's current settings; points with insufficient history have `baseline: null`. Maximum range 400 days.

### 6.5 Alerts

The machine-readable contract for every endpoint is the committed file [`openapi/openapi.json`](../../openapi/openapi.json), regenerated with `make api-client`, which also regenerates the typed frontend definitions `frontend/src/app/core/api/schema.d.ts`; the CI job `contract` fails when either is out of date.

> **TODO (remove the override):** `frontend/package.json` has `"overrides": { "openapi-typescript": { "typescript": "$typescript" } }` because `openapi-typescript` 7.x declares a peer dependency on TypeScript 5 while the app uses TypeScript 6. The override is scoped to that one package and only changes its peer resolution; the tree contains a single TypeScript version. Remove it once a release of `openapi-typescript` supports TypeScript 6.

**`GET /alerts`**

| Param | Type | Notes |
| --- | --- | --- |
| `account_id` | uuid, repeatable | Default: all accounts in scope |
| `campaign_id` | uuid | |
| `metric` | enum, repeatable | Matches any anomaly in the alert |
| `severity` | `critical \| warning \| info`, repeatable | |
| `status` | `open \| acknowledged \| dismissed \| false_positive \| retracted`, repeatable | Default: all except `retracted` |
| `from`, `to` | date | On `metric_date` |
| `muted` | bool | |
| `sort` | `-metric_date` (default) \| `severity` \| `-created_at` | |
| `page`, `page_size` | int | |

Item:
```json
{
  "id": "5d2b…",
  "account": { "id": "7c0…", "name": "Décor Store" },
  "campaign": { "id": "c9e…", "name": "Campaign X" },
  "metric_date": "2026-12-16",
  "severity": "critical",
  "status": "open",
  "headline": "Spend is 3.2× the 14-day average for Campaign X (₹12,400 vs ₹3,880) on 16 Dec 2026.",
  "anomaly_count": 3,
  "is_muted": false,
  "created_at": "2026-12-17T01:05:12Z"
}
```

**`GET /alerts/{alert_id}`** adds:
```json
{
  "what_to_check": "Check for recent budget or bid changes, new keywords or audiences, and whether the campaign's daily budget was edited.",
  "anomalies": [
    {
      "metric": "cost", "direction": "spike", "rule": "zscore", "method": "zscore",
      "observed": 12400.0, "observed_display": "₹12,400",
      "baseline": 3880.0, "baseline_display": "₹3,880",
      "spread": 420.0, "spread_effective": 420.0,
      "z_score": 20.29, "ratio": 3.20, "threshold": 3.0,
      "window_start": "2026-12-02", "window_end": "2026-12-15", "baseline_days": 14,
      "severity": "critical", "status": "active"
    }
  ],
  "events": [
    { "type": "created", "at": "2026-12-17T01:05:12Z", "user": null, "from_value": null, "to_value": "critical", "note": null }
  ],
  "notifications": [
    { "channel": "email", "recipient": "m***@example.com", "status": "sent", "sent_at": "2026-12-17T01:05:40Z", "severity": "critical" }
  ]
}
```
Each notification carries the alert `severity` at the time it was made: when severity rises the alert gets a second notification per recipient (an update), so the same person can appear once per severity. Email recipients are partly masked in API responses (`m***@example.com`); an in-app notification shows the masked address of its user. Event `user` is masked the same way. `anomaly_count` counts **active** anomalies; `anomalies` lists active ones first, then retracted ones; within each group the order is severity (critical, warning, info), then metric order from the alert-message spec (cost, conversions, clicks, impressions, ctr, cpc, cvr, cpa). The UI and e-mails keep this order. Events also carry `from_value` and `to_value` (statuses or severities).

**`PATCH /alerts/{alert_id}`**
```json
{ "status": "acknowledged", "note": "Budget typo fixed in Google Ads" }
```
→ `200` updated alert detail; `409 INVALID_STATUS_TRANSITION`; `404`. Allowed moves: `open` → `acknowledged`, `dismissed`, `false_positive`; `acknowledged` → `dismissed`, `false_positive`. Repeating the current status returns `200` without a new event. `retracted` is system-only and is rejected with `422`.

**`POST /alerts/bulk-status`**
```json
{ "alert_ids": ["5d2b…", "9a1c…"], "status": "acknowledged", "note": null }
```
→ `200` `{ "updated": ["5d2b…"], "failed": [{ "id": "9a1c…", "code": "INVALID_STATUS_TRANSITION" }] }` (max 100 IDs; out-of-scope IDs reported as `NOT_FOUND`).

### 6.6 Notifications and mutes

> **Build order:** the `/notifications` endpoints need a logged-in user, so they ship in PR-18 (with the unread count), not PR-12. PR-12 covers `GET /alerts` and `GET /alerts/{alert_id}` only.

- `GET /notifications?unread=true&page=1` → page of the signed-in user's delivered in-app notifications, newest first: `id, alert_id, severity, campaign_name, headline, created_at, read_at`. `skipped_muted` rows never appear. Someone else's notification is `404`.
- `GET /notifications/unread-count` → `{ "count": 3 }` (polled every 60 s by the frontend).
- `POST /notifications/{id}/read` → `204`.
- `POST /campaigns/{campaign_id}/mutes` body `{ "days": 3, "reason": "Sale launch" }` (`days` ∈ 1, 3, 7, 14, otherwise `422`) → `201` `{ id, campaign_id, starts_at, ends_at, reason }`. While a mute is active, new alerts of the campaign are stored with `is_muted = true` and their notifications are recorded as `skipped_muted` (no delivery).
- `DELETE /campaigns/{campaign_id}/mutes/{mute_id}` → `204`.

### 6.7 Settings

**`GET /accounts/{account_id}/settings`**
```json
{
  "method": "zscore",
  "window_days": 14,
  "threshold": 3.0,
  "min_history_days": 7,
  "lookback_days": 3,
  "conversion_lag_days": 2,
  "min_volume": {
    "impressions_for_ctr": 500,
    "clicks_for_cpc": 20,
    "clicks_for_cvr": 30,
    "conversions": 2,
    "cost": 1.0
  },
  "zero_conversion": { "min_baseline": 3, "min_click_share": 0.5 },
  "channels": {
    "in_app": true,
    "email": true,
    "email_min_severity": "warning",
    "email_recipients": ["meera@example.com"]
  },
  "updated_at": "2026-12-10T09:12:00Z"
}
```

`PUT` takes the same shape (all fields required, unknown fields rejected) and returns it; validation errors are 422 with field paths such as `min_volume.clicks_for_cvr`. Changes are logged to `settings_history` (one row per changed field, field = `detection_settings` column name, so the minimum cost appears as `min_cost_micros`) and apply from the next detect run. `GET .../settings/history` is paginated, newest first: `field, old_value, new_value, changed_by` (email), `changed_at`.

### 6.8 Job runs and status

- `GET /job-runs?job_type=pipeline&status=failed&page=1` → runs with counts and errors (error messages are safe for display).
- `GET /job-runs/{run_id}` → the run plus `children`: every run below it (per-account ingest and detect runs, notify), oldest first, each with `parent_run_id`. Runs are listed when they touched an account in the caller's scope, or no account at all; children of other accounts are left out. Unexpected failures show a generic `error_message` (the details are in the server log); `details` holds backfill facts such as `dry_run`.
- `GET /status` → stale when the latest top-level `pipeline`/`ingest` run `failed` or was `partial` (`reason: last_run_failed`, time in `DISPLAY_TIME_ZONE`), or when none succeeded in the last 26 hours (`no_recent_success`):
```json
{
  "data_stale": true,
  "reason": "last_run_failed",
  "message": "Data may be out of date: last update failed at 06:32 on 17 Dec 2026.",
  "last_success_at": "2026-12-16T01:04:10Z",
  "latest_run": { "id": "r12…", "status": "failed", "error_code": "AUTH_FAILED" }
}
```

### 6.9 Admin

**`POST /admin/jobs/backfill`**
```json
{ "account_id": "7c0…", "from": "2026-11-01", "to": "2026-11-30", "dry_run": true, "notify": false }
```
→ `202 Accepted` `{ "run_id": "r13…" }`. In the cloud, the endpoint starts the Cloud Run job with overrides; locally it runs in a background task (`JobRunner`; the cloud runner arrives with PR-23). `409 JOB_ALREADY_RUNNING` if a lock is held. `from`–`to` is at most 400 days (422 otherwise); an account outside the caller's scope is 404. A dry run keeps one run record whose `details` hold the summary, and saves and sends nothing else.

**`POST /admin/jobs/pipeline`**
```json
{ "source": "dataset", "manifest": "data/manifests/synthetic_mini.yaml" }
```
`source` is `dataset`, `google_ads` or `all`; `manifest` (a server-side `.yaml` path that must exist) is required for `dataset`. → `202 Accepted` `{ "run_id": "…" }` (for `all`, the id of the first pipeline run). `403 FORBIDDEN` for a non-admin, `409 JOB_ALREADY_RUNNING` when an account of that source is being ingested or scored.

### 6.10 Health

- `GET /health` → `200 {"status":"ok"}` (no DB call).
- `GET /ready` → `200 {"status":"ready"}` or `503` if `SELECT 1` fails.

---

## 7. Security controls at the API layer

| Control | Setting |
| --- | --- |
| CORS | Allow only the frontend origin; credentials allowed for `/auth/*` |
| Security headers | `Strict-Transport-Security`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin`, `Content-Security-Policy` on the frontend container |
| Input validation | Pydantic models with strict types, enums and ranges; unknown fields rejected (`extra="forbid"`) |
| Output filtering | Response models list exact fields; no ORM objects returned directly |
| Rate limiting | Login lockout (DB-backed); Cloud Run max instances caps abuse cost |
| Logging | Request ID, user ID, path, status, duration; never tokens, passwords or full emails |
| Dependency on scope | Every data router depends on `Scope`; a test enumerates all routes and asserts the dependency is present |

## 8. Frontend integration

- TypeScript client and types are generated from `openapi.json` in CI; a check fails the build if the committed client is out of date.
- An HTTP interceptor adds the bearer token, and on `401 TOKEN_EXPIRED` calls `/auth/refresh` once, then retries the original request.
- All list screens keep filters in the URL query string, so links are shareable (AC-22.2).

## 9. Changes and deprecation

- Additive changes ship in `v1` and are listed in `CHANGELOG.md`.
- A field to be removed is first marked `deprecated` in OpenAPI for at least one release.
- The frontend and backend deploy from the same commit, so `v1` never has to support old clients in this project; the rules exist to practise good API habits.

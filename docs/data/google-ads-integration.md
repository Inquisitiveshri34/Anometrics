# Anometrics — Google Ads API Integration

> How Anometrics connects to the Google Ads API: the access model after the 2026 developer-token sunset, one-time setup, configuration, the exact GAQL queries, field mapping, streaming and paging, error handling and retries, quota budget, API version lifecycle, adapter code outline, testing and troubleshooting.

| Field | Value |
| --- | --- |
| Document | `docs/data/google-ads-integration.md` |
| Version | 0.1 (draft) |
| Author | Diya Shrivastava |
| Last updated | 2026-12-20 (access-model facts checked 2026-12-17; client library and API version checked 2026-12-20) |
| Library | `google-ads` **35.2.0** (pinned in `backend/pyproject.toml` and `uv.lock`); it ships API `v23`–`v26`, so `v26` is the pinned API version (checked 2026-12-20 against the installed package) |
| Code | `backend/anometrics/sources/google_ads.py` |
| Related | [data-sources](data-sources.md) · [FR-01 – FR-03, FR-17, FR-23](../requirements/functional-requirements.md#e2--data-ingestion) · [risk-register R1, R2, R11, R12](../planning/risk-register.md) |

> **Facts in this document change often.** The Google Ads API now ships frequent releases and changed its access model in 2026. Re-check the official release notes, access-level page and client-library changelog before each milestone that touches this integration, and update the "checked on" date above.

---

## 1. Scope of the integration

| In scope | Out of scope |
| --- | --- |
| Read account metadata (name, currency, time zone, test flag) | Any **mutate** call (creating, editing, pausing) |
| Read campaign list and statuses | Ad-group, keyword, ad, search-term reports |
| Read daily campaign metrics (impressions, clicks, cost, conversions, conversion value) | Hourly segments |
| OAuth2 refresh-token flow for one operator identity | Multi-tenant OAuth (each user connecting their own Google account) |

Read-only by construction: the adapter only ever calls `GoogleAdsService.SearchStream` / `Search` (DF-8).

---

## 2. Access model after the developer-token sunset

As of the check date:

| Fact | Detail | Effect on Anometrics |
| --- | --- | --- |
| **Developer tokens sunset on 9 September 2026** | Access levels moved to Google Cloud projects. New developers don't need a developer token or a manager account to start. | No developer token in config (FR-01 rule 3) |
| **Developer-token header ignored** | The API ignores a token if sent; Google says a future major version will reject it | The adapter must **not** send one |
| **Test access** | Granted when the Google Ads API is enabled in a Cloud project; test accounts only; 15,000 operations/day | Enough for all development (a daily run uses ~2–3 operations per account) |
| **Explorer access** | Applied for on the Google Ads API Overview page in the Cloud Console; production accounts with up to 2,880 operations/day; mostly automated review; some feature restrictions | Only needed for the optional production-account path (S4) |
| **Basic / Standard access** | Basic needs brand verification of the Cloud project; Standard needs manual review | Not needed |
| **Client libraries** | Updated versions work without a developer token | Use the latest `google-ads` Python library supporting the pinned API version; confirm in its changelog |

## 3. One-time setup (operator runbook)

| Step | Action | Output |
| --- | --- | --- |
| 1 | Create (or reuse) a Google Cloud project for Anometrics | Project ID |
| 2 | **Enable the Google Ads API** in the project | Test access granted to the project |
| 3 | Configure the **OAuth consent screen** (External, app name "Anometrics", your email as test user) and add the scope `https://www.googleapis.com/auth/adwords` | Consent screen |
| 4 | Create an **OAuth client** (type *Desktop app*) | Client ID + client secret |
| 5 | Using a Google account that is **not linked to any production Google Ads manager account**, create a **test manager account** from the test-account sign-up link in Google's "Test accounts" guide | Test manager customer ID (shown with a red "Test account" label) |
| 6 | Inside the test manager, create a **test client account** and 3–4 campaigns in the Google Ads UI (they won't serve) | Test client customer ID |
| 7 | Run the client library's OAuth helper (e.g. its `generate_user_credentials` example) with the client ID/secret, sign in as the test-manager Google account, grant the scope | **Refresh token** |
| 8 | Store client ID, client secret, refresh token and login customer ID (the **test manager** ID, digits only) in `.env` locally and in **Secret Manager** for the cloud | Secrets |
| 9 | `anometrics accounts add --google-ads <test_client_customer_id>` | Account row with name, currency, time zone (AC-04.1) |
| 10 | `anometrics ingest --account <id>` once; confirm a `succeeded` run with 0 metric rows and campaigns synced | Smoke test passed |

**Refresh-token lifetime caveat (R11).** While an OAuth consent screen is in *Testing* publishing status, Google issues refresh tokens that can expire after about a week. If scheduled runs start failing with `AUTH_FAILED`, either regenerate the token (step 7) or move the consent screen to *In production* (for a single-developer app this typically means accepting an "unverified app" warning when you sign in yourself). Check Google's current OAuth policy before choosing; record the choice in the decision log.

## 4. Configuration

| Variable | Example | Secret | Purpose |
| --- | --- | --- | --- |
| `GOOGLE_ADS_CLIENT_ID` | `123…apps.googleusercontent.com` | yes | OAuth client |
| `GOOGLE_ADS_CLIENT_SECRET` | `GOCSPX-…` | yes | OAuth client |
| `GOOGLE_ADS_REFRESH_TOKEN` | `1//0g…` | yes | Long-lived credential |
| `GOOGLE_ADS_LOGIN_CUSTOMER_ID` | `1234567890` | no | Manager account used to access client accounts (digits only) |
| `GOOGLE_ADS_USE_PROTO_PLUS` | `true` | no | Library message type; `true` gives friendlier Python objects |
| `ANOMETRICS_GOOGLE_ADS_API_VERSION` | `v26` | no | Pinned API version (NFR-15) |
| `ANOMETRICS_BACKOFF_BASE_SECONDS` | `2` | no | First backoff delay in seconds; doubles each attempt, 5 attempts in total (FR-03). Tests set `0` |
| `ANOMETRICS_GOOGLE_ADS_FAKE` | path to a script JSON | no | Offline fake instead of the real API (tests only; refused when `ANOMETRICS_ENV=cloud`, see §11) |

`.env` is read for the `GOOGLE_ADS_*` names too (the library itself only looks at the process environment). A `GOOGLE_ADS_DEVELOPER_TOKEN` in the environment is dropped before the client is built.

The client is built with the library's environment loader and an explicit version, e.g. `GoogleAdsClient.load_from_env(version=settings.google_ads_api_version)`. No developer token variable is set.

---

## 5. Queries (GAQL)

### 5.1 Account metadata

```sql
SELECT
  customer.id,
  customer.descriptive_name,
  customer.currency_code,
  customer.time_zone,
  customer.test_account,
  customer.manager
FROM customer
LIMIT 1
```

Rejected for ingestion if `customer.manager = true` (metrics must be read from client accounts, not managers).

### 5.2 Campaign list

```sql
SELECT
  campaign.id,
  campaign.name,
  campaign.status,
  campaign.advertising_channel_type
FROM campaign
WHERE campaign.status != 'REMOVED'
```

### 5.3 Daily metrics

```sql
SELECT
  campaign.id,
  segments.date,
  metrics.impressions,
  metrics.clicks,
  metrics.cost_micros,
  metrics.conversions,
  metrics.conversions_value
FROM campaign
WHERE segments.date BETWEEN '{start}' AND '{end}'
  AND campaign.status != 'REMOVED'
```

- `{start}` and `{end}` are `YYYY-MM-DD` in the **account's** time zone (the API reports dates in the account time zone).
- Dates are inserted only from typed `date` objects formatted by code, never from user input, so the query cannot be manipulated.
- Rows where all selected metrics are zero are **not returned** when segmenting by date; this is why gap-filling (FR-17) exists.

## 6. Field mapping

| GAQL field | Type in API | Anometrics column | Conversion |
| --- | --- | --- | --- |
| `customer.id` | int64 | `accounts.external_id` | to string, no dashes |
| `customer.descriptive_name` | string | `accounts.name` | — |
| `customer.currency_code` | string | `accounts.currency_code` | — |
| `customer.time_zone` | string | `accounts.time_zone` | IANA name |
| `campaign.id` | int64 | `campaigns.external_id` | to string |
| `campaign.name` | string | `campaigns.name` | — |
| `campaign.status` | enum | `campaigns.status` | `ENABLED`/`PAUSED`/`REMOVED`; others → `UNKNOWN` |
| `campaign.advertising_channel_type` | enum | `campaigns.channel_type` | enum name |
| `segments.date` | string `YYYY-MM-DD` | `daily_metrics.metric_date` | parse to `date` |
| `metrics.impressions` | int64 | `impressions` | — |
| `metrics.clicks` | int64 | `clicks` | — |
| `metrics.cost_micros` | int64 | `cost_micros` | already micros |
| `metrics.conversions` | double | `conversions` | to `Decimal`, 4 dp |
| `metrics.conversions_value` | double | `conversion_value_micros` | × 1,000,000, round half-even to int |

## 7. Streaming and paging

| Method | Behaviour | Use in Anometrics |
| --- | --- | --- |
| **SearchStream** | One request; the whole result streams back over a single connection; faster for multi-page results | **Default** for daily metrics |
| **Search** | Pages of up to **10,000 rows**; since API v19 the page size is fixed and `page_size` can't be set; follow `next_page_token` until empty | Used for small metadata queries via the library's iterator, which pages automatically |

At demo scale a daily-metrics query returns at most a few hundred rows (campaigns × 3 days), so both are fast; SearchStream is chosen because it is the documented best practice for reports and avoids page handling (decision D21). If a stream breaks mid-way, the **whole query is retried**: it is read-only and the upsert is idempotent.

---

## 8. Errors, retries and quotas

### 8.1 Error handling table

| Condition | How it shows | Retry? | Run result | Error code |
| --- | --- | --- | --- | --- |
| Rate limit (QPS) | `QuotaError.RESOURCE_TEMPORARILY_EXHAUSTED` | **Yes**: exponential backoff with jitter, base 2 s, ×2, max 5 attempts; wait at least any `retry_delay` the error returns | Continue | — (logged) |
| Daily operation quota | `QuotaError.RESOURCE_EXHAUSTED` | **No** (retrying won't help until the quota resets) | Account `partial` | `QUOTA_EXHAUSTED` |
| Transient server/network | gRPC `UNAVAILABLE`, `DEADLINE_EXCEEDED`, `INTERNAL` | Yes, same backoff | Continue | — |
| Expired/revoked refresh token | OAuth `invalid_grant` / `AuthenticationError` | No | Account `failed` | `AUTH_FAILED` |
| No access to customer / wrong login customer | `AuthorizationError` (e.g. user permission denied, customer not enabled) | No | Account `failed` | `ACCOUNT_NOT_ACCESSIBLE` |
| Project lacks needed access level (e.g. production account with Test access) | `AuthorizationError` | No | Account `failed` | `ACCOUNT_NOT_ACCESSIBLE` (the code does not tell it apart from the row above yet; `ACCESS_LEVEL_INSUFFICIENT` is reserved) |
| Bad query (bug) | `QueryError` | No | Account `failed` | `QUERY_ERROR` |
| Unsupported API version (sunset) | Version error / not found (gRPC `UNIMPLEMENTED` / `NOT_FOUND`) | No | Run `failed`; remaining accounts are not tried | `API_VERSION_UNSUPPORTED` |
| Retries used up | 5 failed attempts in a row | — | Account `failed` | `RATE_LIMITED` |
| Anything else | Unknown error | No | Account `failed` | `SOURCE_ERROR` |

The `request_id` returned with every Google Ads API failure is logged (not the credentials), which is what Google support asks for.

### 8.2 Backoff schedule

| Attempt | Base delay | With jitter (±25%) |
| --- | --- | --- |
| 1 → 2 | 2 s | 1.5–2.5 s |
| 2 → 3 | 4 s | 3–5 s |
| 3 → 4 | 8 s | 6–10 s |
| 4 → 5 | 16 s | 12–20 s |
| after 5 | give up | account `failed`, `RATE_LIMITED` |

If the error carries a `retry_delay` larger than the computed delay, that value is used.

### 8.3 Operation budget

| Call | Operations per account per day |
| --- | --- |
| Account metadata | 1 |
| Campaign list | 1 |
| Daily metrics stream | 1 |
| **Total** | **≈ 3** |

Even 100 accounts would use ~300 of the 15,000 daily operations available with Test access. Backfills of long ranges use one stream per account per range, so they don't multiply the cost.

## 9. API version lifecycle (NFR-15)

| Practice | Detail |
| --- | --- |
| Pin | `ANOMETRICS_GOOGLE_ADS_API_VERSION` (currently planned: the v26 line) + library version pinned in `uv.lock` |
| Watch | Monthly check of the Google Ads API release notes and deprecation/sunset schedule (runbook task) |
| Upgrade | Bump version in a dedicated PR; run integration tests against fixtures; one manual smoke run against the test account |
| Lead time | Upgrade well before the pinned version's announced sunset (major versions are available for about a year) |
| Fields used | Only long-standing fields (customer, campaign, segments.date, core metrics) to minimise upgrade work |

## 10. Adapter outline

`GoogleAdsSource(settings, accounts=..., sleeper=...)` in `sources/google_ads.py` implements `SourceAdapter`:

- `accounts` is a callable returning the active `google_ads` accounts (built from the database by `services/google_ads.py`), so the source never touches the database.
- `fetch_account(customer_id)` runs the §5.1 query through `search`, rejects managers (`MANAGER_ACCOUNT`), and backs `accounts add --google-ads`. `refresh_account` does the same for a known account at the start of every ingest, so renames and time-zone changes arrive.
- `list_campaigns` runs §5.2 through `search`; iterating the result reads every page.
- `fetch_daily_metrics` runs §5.3 through `search_stream`. Each attempt reads the whole stream into a list, so a mid-stream failure retries the whole query and the upsert stays idempotent.
- Every call goes through `BackoffPolicy.call` with `classify(error_kind(exc))` (`sources/google_ads_errors.py`). Retryable kinds sleep and try again; `stop_account` and `stop_run` decisions, and exhausted retries (`RATE_LIMITED`), surface as `AccountStopped` / `RunStopped` with a fixed message and a stable code. No text from the library exception is copied into messages, so credentials cannot leak.
- The ingest job records `partial` for `QUOTA_EXHAUSTED` and `failed` for every other account-level code; a `RunStopped` fails the parent run and skips the remaining accounts.
- The login customer ID comes from the environment and is applied by the library to every request.

## 11. Testing

| Level | What | How |
| --- | --- | --- |
| Unit | Row mapping, micros conversion, query building, error classification, backoff schedule | Fake result objects; injected sleeper |
| Integration | Adapter + ingest job + database | A `FakeGoogleAdsService` (`sources/google_ads_fake.py`) driven by a JSON script, returning fixture batches (including empty results, a mid-stream failure, two rate-limit errors then success, a quota error, an auth error) |
| Contract | Fixture shapes match the pinned API version | Fixtures recorded once from the real test account (metadata/campaigns) and hand-built metric rows following the documented field types; re-checked at each version bump |
| Manual smoke | Real call to the test account | Step 10 of §3, before each release and after each version bump |

No automated test calls the real API in CI (it would need secrets and could hit quotas).

## 12. Security

- Credentials only in env/Secret Manager; the service account of the pipeline job is the only identity allowed to read them.
- Logs include customer ID, run ID and Google `request_id`; never tokens, client secrets or full responses.
- OAuth scope is the single `adwords` scope Google requires; the code has no mutate paths.
- When the project ends, revoke the OAuth grant in the Google account's security settings and delete the secrets.

## 13. Troubleshooting

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| `AUTH_FAILED` after about a week | Refresh token from a consent screen in *Testing* status expired | Regenerate token (§3 step 7) or change publishing status (see caveat) |
| `ACCOUNT_NOT_ACCESSIBLE` | Wrong login customer ID, or the client account isn't under that manager | Use the test **manager** ID as login customer ID; check the hierarchy |
| `ACCESS_LEVEL_INSUFFICIENT` | Calling a production account with only Test access | Apply for Explorer access, or use a test account |
| Ingest succeeds with 0 rows | Expected for test accounts (no metrics) | Use the dataset source for metrics |
| Query works in UI tools but fails in code | API version differs | Check `ANOMETRICS_GOOGLE_ADS_API_VERSION` and library version |
| Developer-token warnings in old examples | Examples written before the 2026 sunset | Remove `developer_token` from config; update the library |

## 14. Fake script format (tests)

`ANOMETRICS_GOOGLE_ADS_FAKE=/path/script.json` replaces the real API. Keys: `customers`, `campaigns`, `metrics` (all keyed by customer ID), `errors` (`{customer: {"search": [...], "search_stream": [...]}}`, consumed one entry per call, in order), and optional `page_size` / `batch_size`. An error entry is an error kind from §8 (for example `RESOURCE_TEMPORARILY_EXHAUSTED`) or `UNAVAILABLE_MID_STREAM` (first batch, then `UNAVAILABLE`). Metric rows come back only when their date is inside the query's `BETWEEN` range. The adapter refuses the fake when `ANOMETRICS_ENV=cloud`. Example scripts: `backend/tests/fixtures/google_ads/`.

# Anometrics — Acceptance Criteria

> Testable conditions for every user story, written as **Given / When / Then** scenarios. A story is "done" only when all its criteria pass (plus the general Definition of Done below). Criteria IDs follow the story: **AC-10.2** is the second criterion of **US-10**.

| Field | Value |
| --- | --- |
| Document | `docs/requirements/acceptance-criteria.md` |
| Version | 0.1 (draft) |
| Author | Diya Shrivastava |
| Last updated | 2026-12-17 |
| Related | [user-stories](user-stories.md) · [functional-requirements](functional-requirements.md) · [test-strategy](../testing/test-strategy.md) |

---

## 1. Definition of Done (applies to every story)

A story is done when:

1. All its acceptance criteria pass as automated tests where the "Test" column says so, or as a recorded manual check otherwise.
2. Code is merged to `main` through a pull request with CI green (lint, type check, tests, coverage gates).
3. Related docs are updated in the same PR (requirements, design doc, API doc, README if user-visible).
4. No new high or critical findings from dependency or secret scanning.
5. The feature works in the local Docker stack; P1 stories also work on the Cloud Run deployment.

## 2. Shared test fixtures

Criteria below refer to these fixtures (defined in `backend/tests/fixtures/` and described in [test-strategy](../testing/test-strategy.md)):

| Fixture | Contents |
| --- | --- |
| **acct_A** | Account "Décor Store", currency INR, time zone Asia/Kolkata, linked to **user_meera** |
| **acct_B** | Account "Client B", linked to **user_arjun** only |
| **camp_X** | Campaign "Campaign X" in acct_A. Last 14 clean days: spend mean ₹3,880, sample std ₹420; clicks mean 400/day; conversions mean 12/day |
| **camp_small** | Campaign in acct_A with clicks mean 8/day and conversions mean 0.4/day |
| **ds_synth_v1** | Synthetic dataset + manifest with planted anomalies (spend spike ×3.2, zero-conversion run, CPC spike ×2) |

Money values are shown in rupees for readability; storage is in micros.

---

## E1 — Access

### US-01 — Log in
| ID | Scenario | Test |
| --- | --- | --- |
| AC-01.1 | **Given** user_meera exists with a valid password, **when** she submits the correct email and password, **then** she receives an access token, a refresh cookie (`HttpOnly`, `Secure`, `SameSite=Strict`) is set, and she lands on the dashboard for acct_A. | I, E |
| AC-01.2 | **Given** a wrong password, **when** she submits the form, **then** she sees "Email or password is incorrect" (the same message as for an unknown email) and no token is issued. | I |
| AC-01.3 | **Given** 5 failed attempts for the same email within 10 minutes, **when** a 6th attempt is made (even with the right password), **then** login is refused with HTTP 429 and a "try again in 10 minutes" message. | I |
| AC-01.4 | **Given** no access token, **when** any data endpoint is called, **then** the API returns 401. | I |

### US-02 — Multiple accounts
| ID | Scenario | Test |
| --- | --- | --- |
| AC-02.1 | **Given** user_arjun is linked to acct_B and a second account acct_C, **when** he opens the account switcher, **then** exactly those two accounts are listed. | E |
| AC-02.2 | **Given** user_arjun selects "All accounts" on the alert list, **then** alerts from acct_B and acct_C appear, each labelled with its account name. | I, E |
| AC-02.3 | **Given** user_meera, **when** she requests acct_B's campaigns, alerts or settings by ID, **then** every request returns 404. | I (cross-account suite) |

### US-03 — Session expiry and logout
| ID | Scenario | Test |
| --- | --- | --- |
| AC-03.1 | **Given** an access token older than 15 minutes, **when** it is used, **then** the API returns 401 and the frontend silently refreshes using the refresh cookie and retries once. | I, E |
| AC-03.2 | **Given** a user clicks Log out, **then** the refresh token is revoked server-side, the cookie is cleared, and a later refresh attempt returns 401. | I |
| AC-03.3 | **Given** a refresh token older than 7 days, **when** refresh is attempted, **then** it fails and the user is sent to the login page. | I |

## E2 — Ingestion

### US-04 — Connect Google Ads
| ID | Scenario | Test |
| --- | --- | --- |
| AC-04.1 | **Given** valid OAuth client ID, secret, refresh token and login customer ID in the environment, **when** `anometrics accounts add --google-ads <customer_id>` runs, **then** the account is created with its name, currency and time zone read from the API. | M (real test account), I (mock) |
| AC-04.2 | **Given** a revoked refresh token, **when** an ingest runs, **then** the run ends `failed` with error code `AUTH_FAILED` and the message names the steps to generate a new token; no secret value appears in logs. | I |
| AC-04.3 | **Given** a customer ID the credentials cannot access, **when** the account is added, **then** the command fails with `ACCOUNT_NOT_ACCESSIBLE` and suggests checking the login customer ID. | I |

### US-05 — Automatic daily pull
| ID | Scenario | Test |
| --- | --- | --- |
| AC-05.1 | **Given** the scheduler triggers ingest at the configured time, **when** the run finishes, **then** `daily_metrics` holds rows for every enabled campaign for `run_date − 3 … run_date − 1` in each account's time zone. | I |
| AC-05.2 | **Given** the mock API returns `RESOURCE_TEMPORARILY_EXHAUSTED` twice and then succeeds, **when** ingest runs, **then** it waits with growing delays, succeeds on the third attempt, and the run status is `succeeded`. | I |
| AC-05.3 | **Given** the mock API returns `RESOURCE_EXHAUSTED` (daily quota), **then** the job does not retry, marks that account `partial` with `QUOTA_EXHAUSTED`, and continues with other accounts. | I |
| AC-05.4 | **Given** a result set larger than one page in Search mode, **then** all pages are read and the row count equals the fixture total. | U |

### US-06 — Load a dataset
| ID | Scenario | Test |
| --- | --- | --- |
| AC-06.1 | **Given** ds_synth_v1 and its valid manifest, **when** `anometrics ingest --source dataset --manifest data/manifest.yaml` runs, **then** all rows load, money is stored in micros, and accounts/campaigns are created with `source = dataset`. | I |
| AC-06.2 | **Given** a manifest missing `column_map.date`, **then** the run stops before loading anything and lists the validation error with its path (`column_map.date: required`). | U |
| AC-06.3 | **Given** a CSV whose checksum differs from `checksum_sha256`, **then** the run stops with `CHECKSUM_MISMATCH`. | U |
| AC-06.4 | **Given** `--as-of 2026-02-15`, **then** only rows up to 2026-02-14 are loaded, as if today were 15 February. | I |

### US-07 — Late conversions corrected
| ID | Scenario | Test |
| --- | --- | --- |
| AC-07.1 | **Given** camp_X has 9 conversions stored for day D, **when** the next run re-fetches D and the source now reports 12, **then** the stored value becomes 12 and `revision` increases by 1. | I |
| AC-07.2 | **Given** the same ingest runs twice with unchanged source data, **then** the second run changes no metric values and creates no new rows. | I |

### US-08 — Zero days filled
| ID | Scenario | Test |
| --- | --- | --- |
| AC-08.1 | **Given** a successful fetch where camp_X (ENABLED) returned no row for day D, **then** a row with all metrics 0 and `is_filled = true` exists for D. | I |
| AC-08.2 | **Given** the fetch for the account **failed**, **then** no filled rows are created for that range. | I |
| AC-08.3 | **Given** a PAUSED campaign with no row for D, **then** no filled row is created. | I |

### US-09 — Run log
| ID | Scenario | Test |
| --- | --- | --- |
| AC-09.1 | **Given** any ingest or detect run, **then** a `job_runs` record exists with run ID, type, start/end, rows read/upserted, status and error fields, and every log line of that run carries the same run ID. | I |

### US-27 — Names and status sync
| ID | Scenario | Test |
| --- | --- | --- |
| AC-27.1 | **Given** a campaign renamed in the source, **when** ingest runs, **then** its name updates and its internal ID and history are unchanged. | I |
| AC-27.2 | **Given** a campaign changed to PAUSED on day D, **then** it is not gap-filled or scored from D onward, and it still appears in history views. | I |

## E3 — Detection

### US-10 — Spend spike
| ID | Scenario | Test |
| --- | --- | --- |
| AC-10.1 | **Given** camp_X with baseline spend mean ₹3,880 and std ₹420, **when** yesterday's spend is ₹12,400, **then** an anomaly is stored: metric `cost`, direction `spike`, z ≈ 20.3, ratio ≈ 3.2, severity `critical`. | U |
| AC-10.2 | **Given** yesterday's spend is ₹4,500 (z ≈ 1.5), **then** no anomaly is stored. | U |
| AC-10.3 | **Given** ds_synth_v1 replayed day by day, **then** the planted spend spike is detected on its planted date (recall for this label = 1). | EV |
| AC-10.4 | **Given** a past spike day is stored as an anomaly, **when** the next days are scored, **then** that day is excluded from their baseline window. | U |

### US-11 — Zero conversions
| ID | Scenario | Test |
| --- | --- | --- |
| AC-11.1 | **Given** camp_X (baseline 12 conversions/day, 400 clicks/day), **when** yesterday has 0 conversions and 380 clicks, **then** a `critical` anomaly with rule `zero_conversion` is stored on the morning run for yesterday (not delayed by the conversion lag). | U, I |
| AC-11.2 | **Given** 0 conversions **and** 0 clicks (campaign stopped), **then** the zero-conversion rule does **not** fire; the clicks/cost drop is reported by the general rule instead. | U |
| AC-11.3 | **Given** camp_small (0.4 conversions/day baseline) has 0 conversions, **then** no zero-conversion anomaly is stored. | U |

### US-12 — Ignore tiny campaigns
| ID | Scenario | Test |
| --- | --- | --- |
| AC-12.1 | **Given** camp_small (8 clicks/day), **when** its CVR changes from 5% to 25%, **then** CVR is skipped with reason `LOW_VOLUME` and no anomaly is stored. | U |
| AC-12.2 | **Given** a campaign with only 5 clean baseline days, **then** all metrics are skipped with reason `INSUFFICIENT_HISTORY`. | U |

### US-13 — Tune detection
| ID | Scenario | Test |
| --- | --- | --- |
| AC-13.1 | **Given** Sana sets acct_A to method `mad`, window 28, threshold 3.5, **when** the next detect run happens, **then** anomalies record `method = mad`, a 28-day window and use the new threshold. | I |
| AC-13.2 | **Given** she enters threshold 9, **then** the form shows "Threshold must be between 2.0 and 5.0" and nothing is saved. | U, E |
| AC-13.3 | **Given** any settings change, **then** a `settings_history` row records old value, new value, user and time. | I |

### US-14 — Numbers stored
| ID | Scenario | Test |
| --- | --- | --- |
| AC-14.1 | **Given** any stored anomaly, **then** it has non-null observed, baseline, spread, effective spread, z-score, ratio, window start/end, baseline day count, method, rule, severity and run ID. | I |

## E4 — Alerts

### US-15 — Plain-language email
| ID | Scenario | Test |
| --- | --- | --- |
| AC-15.1 | **Given** the AC-10.1 anomaly and email enabled, **then** an email is sent with subject `[Critical] Campaign X: spend 3.2× normal` and first line `Spend is 3.2× the 14-day average for Campaign X (₹12,400 vs ₹3,880) on 16 Dec 2026.` | U, I (fake SMTP) |
| AC-15.2 | **Then** the email contains a "What to check" line for spend spikes, a link to the alert detail page, and no z-score in the headline (z-score only in the details section). | U |
| AC-15.3 | **Given** the email provider fails 3 times, **then** the notification is `failed`, the in-app notification still exists, and the alert detail shows "Email not delivered". | I |
| AC-15.4 | **Given** an `info` alert (favourable change), **then** no email is sent by default; an in-app notification is created. | U |

### US-16 — Grouped alert
| ID | Scenario | Test |
| --- | --- | --- |
| AC-16.1 | **Given** camp_X has anomalies on `cost` (critical), `clicks` (warning) and `cpc` (warning) for the same day, **then** exactly one alert exists for (camp_X, day) with severity `critical`, headline about cost, and the other two listed. | U, I |
| AC-16.2 | **Given** a later run adds a `warning` anomaly to that alert, **then** the alert is updated and **no** new email is sent; **given** it adds a higher-severity anomaly to a `warning` alert, **then** a new notification is sent. | I |

### US-17 — Alert status
| ID | Scenario | Test |
| --- | --- | --- |
| AC-17.1 | **Given** an `open` alert, **when** Arjun marks it `acknowledged` with a note, **then** status, user, time and note are saved and shown in the list. | I, E |
| AC-17.2 | **Given** a `dismissed` alert, **when** a change to `open` is attempted, **then** the API returns 409 with "Invalid status change". | U |
| AC-17.3 | **Given** alerts marked `false_positive`, **then** they are counted in the "user-marked false positives" figure in the evaluation report. | I |

### US-18 — Mute campaign
| ID | Scenario | Test |
| --- | --- | --- |
| AC-18.1 | **Given** Campaign X is muted for 3 days, **when** an anomaly occurs in that period, **then** the anomaly and alert are stored with label "muted" but no notification is created. | I |
| AC-18.2 | **Given** the mute period ends, **then** the next anomaly notifies normally. | I |

### US-19 — Unread count
| ID | Scenario | Test |
| --- | --- | --- |
| AC-19.1 | **Given** 3 unread in-app notifications, **then** the header shows a badge "3"; **when** one is opened, **then** the badge shows "2". | E |

## E5 — Dashboard

### US-20 — KPI cards
| ID | Scenario | Test |
| --- | --- | --- |
| AC-20.1 | **Given** acct_A and range "last 7 days", **then** cards show spend, clicks, conversions and CPA for those 7 days and the % change vs the 7 days before. | I, E |
| AC-20.2 | **Given** the period has 0 conversions, **then** CPA shows "—" (not infinity or an error). | U |
| AC-20.3 | **Then** CPA equals Σcost ÷ Σconversions for the period (not the average of daily CPAs). | U |

### US-21 — Trend chart
| ID | Scenario | Test |
| --- | --- | --- |
| AC-21.1 | **Given** Campaign X and metric spend, **then** the chart shows daily values, the baseline line, a shaded band of baseline ± threshold × spread, and a marker on each anomaly day. | E |
| AC-21.2 | **When** an anomaly marker is clicked or activated with the keyboard, **then** the alert detail opens. | E |
| AC-21.3 | **Then** a "Show as table" toggle presents the same data as an accessible table. | E (axe) |

### US-22 — Alert list
| ID | Scenario | Test |
| --- | --- | --- |
| AC-22.1 | **Given** 60 alerts, **then** the list shows 25 per page, newest first, with severity, campaign, account, metric headline, date and status. | I, E |
| AC-22.2 | **When** filtered to severity `critical` and status `open`, **then** only matching alerts are shown and the URL keeps the filters (shareable link). | E |
| AC-22.3 | **When** sorted by severity, **then** critical alerts appear before warning, before info; ties are newest first. | I |

### US-23 — Alert detail
| ID | Scenario | Test |
| --- | --- | --- |
| AC-23.1 | **Given** an alert, **then** the detail shows headline, what-to-check line, each anomaly's method, window dates, baseline days, baseline, spread, z-score and ratio, plus the trend chart for the main metric. | E |

## E6 — Settings

### US-24 — Channels
| ID | Scenario | Test |
| --- | --- | --- |
| AC-24.1 | **Given** email is turned off for acct_A, **then** new alerts create in-app notifications only. | I |
| AC-24.2 | **Given** an invalid recipient email, **then** saving fails with a field-level message. | U |

## E7 — Operations

### US-25 — Job status
| ID | Scenario | Test |
| --- | --- | --- |
| AC-25.1 | **Given** the last scheduled ingest failed, **then** every dashboard page shows a banner "Data may be out of date: last update failed at …" linking to the job status page. | E |
| AC-25.2 | **Given** no ingest has succeeded for 26 hours, **then** the same banner shows "No data update in the last 26 hours". | I |

### US-26 — Re-run and backfill
| ID | Scenario | Test |
| --- | --- | --- |
| AC-26.1 | **Given** `anometrics backfill --account acct_A --from 2026-11-01 --to 2026-11-30 --dry-run`, **then** it prints rows that would change and anomalies that would be created or retracted, and writes nothing. | I |
| AC-26.2 | **Given** a detect job already running for acct_A, **when** a second one starts, **then** the second exits with "Another detect run is in progress for this account". | I |

## E8 — Evaluation

### US-28 — Synthetic data
| ID | Scenario | Test |
| --- | --- | --- |
| AC-28.1 | **Given** the same manifest and seed, **when** the generator runs twice, **then** both CSV files have the same SHA-256 checksum. | U |
| AC-28.2 | **Then** `labels.csv` contains one row per planted anomaly with campaign, metric, type, start date, end date and factor. | U |

### US-29 — Evaluation command
| ID | Scenario | Test |
| --- | --- | --- |
| AC-29.1 | **Given** ds_synth_v1, **when** `anometrics evaluate --manifest data/manifest.yaml --grid default` runs, **then** a results CSV and a Markdown table are written with precision, recall, F1, median detection delay and false alarms per campaign-month for each method × window × threshold combination. | I |
| AC-29.2 | **Then** each result row records manifest ID, dataset checksum, settings and git commit hash. | I |

---

## 3. Coverage summary

| Epic | Stories | Criteria |
| --- | --- | --- |
| E1 | 3 | 10 |
| E2 | 7 | 19 |
| E3 | 5 | 13 |
| E4 | 5 | 12 |
| E5 | 4 | 10 |
| E6 | 1 | 2 |
| E7 | 2 | 4 |
| E8 | 2 | 4 |
| **Total** | **29** | **74** |

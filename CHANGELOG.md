# Changelog

All notable changes to this project are documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added

- Evaluation command, stress datasets and evaluation report: `anometrics evaluate --manifest PATH [--grid default|quick] [--out DIR]` replays a labelled dataset day by day for each settings point in a temporary database that is dropped afterwards (the main tables are untouched) and writes `results.csv`, `results.md` and a per-metric breakdown with dataset checksum and commit; `make eval`; datasets `synthetic_seasonal_v1`, `synthetic_small_v1` and `synthetic_shift_v1`; `make eval-variants` (C at threshold 3.0 and 3.5); `docs/evaluation/` with the experiment log and the report (targets not yet met, defaults unchanged, decisions D24 and D25, OD6 evidence)
- Retention, failure alerts, budget and live demo data: `anometrics retention run [--as-of] [--dry-run]` (daily metrics 400 days, alerts and anomalies 730 days, job runs 90 days, login attempts 30 days, refresh tokens 30 days after expiry) that also runs as a child step of the Sunday pipeline run; a structured `pipeline_finished` log event (`run_id`, `status`, `duration_ms`, counts); JSON logs on standard output for every CLI command; rolling manifests (`date_range: {rolling_days: N, end: yesterday}`, `data generate|validate --today DATE`) and the `demo_live` dataset; `monitoring.sh` (log-based failure alert, uptime check on `/ready`) and `budget.sh` (50 / 90 / 100 % budget alerts); operations runbook and monitoring guide
- Cloud Run deployment, scheduler and deploy workflow: multi-stage non-root production images, nginx with CSP, HSTS, `nosniff` and `Referrer-Policy` and SPA fallback, Cloud Run services and jobs, Cloud Scheduler at 06:30 IST, a Workload Identity (no key) deploy workflow that runs migrations first, `GET /ready` (database check, 503 `NOT_READY`), cloud settings guard rails (`JWT_SIGNING_KEY` of at least 32 characters, explicit `DATABASE_URL`), `CloudRunJobRunner` for the admin endpoints, new settings `GCP_PROJECT`, `GCP_REGION`, `CLOUD_RUN_PIPELINE_JOB`; OD1 (external managed PostgreSQL) and OD4 (nginx on Cloud Run) closed
- Job status page, stale-data banner, backfill with dry run, admin job triggers: `GET /status`, `GET /job-runs` and `/job-runs/{id}`, a Jobs page (last 30 runs, expandable per-account runs, error column), a banner on every page when the last update failed or nothing succeeded in 26 hours, `anometrics backfill --account --from --to [--dry-run] [--notify]` (ordered re-scoring, at most 400 days, a dry run saves nothing and sends nothing), admin-only `POST /admin/jobs/pipeline` and `/admin/jobs/backfill` (202, 409 `JOB_ALREADY_RUNNING`), and `detect` now says when another detect run holds the account lock; new setting `DISPLAY_TIME_ZONE` (default `Asia/Kolkata`)
- Google Ads API source (read-only) with retries and offline fake: OAuth2 without a developer token, pinned API version `v26` (`google-ads` 35.2.0), `Search` for metadata and `SearchStream` with whole-query retry for daily metrics, exponential backoff with jitter, error classification (quota stops only that account, auth and access errors are named, an unsupported version stops the run), a scripted fake for offline tests, `accounts add --google-ads`, and `ingest` / `pipeline` with `--source google_ads`
- Plain-language alert templates and email delivery: spec-exact headlines, "what to check" hints, details and subjects stored on every alert; text and HTML emails per recipient through SMTP (Mailpit locally) with 3 attempts, no duplicate sends, an "Update:" email when severity rises, and "Email not delivered" on the alert page when sending fails; OD2 closed (SMTP); the "Mute this campaign" link in emails opens the mute dialog on the campaign page; demo replays stamp alerts, anomalies and alert history with the simulated as-of day (#17)
- Settings page and API with change history: per-account detection settings (method, window, threshold, history, look-back, lag, minimum volumes, zero-conversion rule) and alert channels, validated on the server and in the form, one history row per changed field; the in-app channel switch is respected by notifications
- Alert workflow, mutes, notifications and unread badge: status changes with notes and history (one by one or in bulk), campaign mutes that store alerts without notifying, in-app notifications with an unread count, and a notifications panel; `demo seed --fixture e2e` now rebuilds the demo data from scratch
- Authentication, account scope, login UI: argon2id passwords, JWT access tokens, rotating refresh cookie with reuse detection, login lockout, `/me`, 404 for anything outside the user's accounts, `users add`/`users link` CLI, login page with silent refresh, user menu with log out, and a not-found page

### Changed

- CPA and CVR are evidence only (OD6 closed, D26): they are stored and shown on an alert only when cost, clicks, impressions or conversions is also anomalous that day, and never open an alert, raise its severity, lead its headline or notify on their own; a conversion-efficiency drop with normal volumes is no longer alerted
- Default detection threshold 3.0 → 3.5 (D24), migration `20270310_0007_detection_defaults` (accounts whose threshold was never changed move to 3.5; chosen thresholds stay)

### Fixed

- A zero-conversion anomaly is no longer retracted two days later by the ordinary conversions z-score pass when the zero still holds (it was missed on seasonal and noisy data)
- A pipeline or ingest that fails before it starts (missing or invalid dataset manifest, a source that cannot be built) is now recorded as a failed run with a readable error, so `/status` and the stale-data banner show it
- Money in API responses no longer carries floating-point noise (KPI `change_abs` was `-18631.460000000006`): every money number (KPI cost and cost per conversion with their previous value and change, campaign table cost and CPA, series values and baseline band for money metrics, alert evidence for money metrics) is rounded to the currency's minor unit at the API boundary; equal amounts now read as "flat" (#14)
- Settings page explains who receives email (only the listed addresses; linked users get in-app only) and warns when email is on with no address
- Alert page delivery status counts people and email recipients once after a severity update (and says "alert + 1 update"); chart normal range and y-axis never go below zero
- Chart y-axis labels no longer repeat on small ranges: whole-number steps when the range allows, otherwise the decimals the step needs (₹8.50); large values keep none

## [0.1.0] — MVP

Milestones M0–M4: from an empty repository to a working dashboard on synthetic data.

### Added

- Repository scaffold
- Backend skeleton with health endpoint, JSON logging, CLI and CI
- Angular skeleton, Docker Compose stack, frontend CI
- Initial database schema and migrations
- Dataset manifest validation and CSV source
- Ingest job with idempotent upsert, lookback, gap-fill and run log
- Synthetic data generator with anomaly injection and labels
- Pure detection core: baseline selection and scoring
- Detection rules: volume, severity, zero-conversion, retractions
- Detect job, grouped alerts, in-app notifications, pipeline and demo seed
- Dashboard API: accounts, KPIs, campaigns, series
- Alert list and detail API; committed OpenAPI contract
- Angular shell, typed API client, Playwright setup
- Overview page: KPI cards, sortable campaign table and latest alerts
- Campaign page with trend chart, baseline band and table view
- Alert list with URL-backed filters, sort and paging across accounts; alert detail with anomalies, chart and history; chart markers open the detail

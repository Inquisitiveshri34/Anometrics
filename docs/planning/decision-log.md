# Anometrics — Decision Log

> Every significant design and technology decision, written as a short Architecture Decision Record (ADR): the context, the options considered, what was decided, and the consequences. Open decisions (OD1–OD7) are listed with the information needed to close them.

| Field | Value |
| --- | --- |
| Document | `docs/planning/decision-log.md` |
| Version | 0.2 (draft — supersedes the decision table in `02-project-description.md` §2) |
| Author | Diya Shrivastava |
| Last updated | 2026-12-17 |
| Related | [architecture](../architecture/architecture.md) · [detection-method](../detection/detection-method.md) · [risk-register](risk-register.md) |

---

## 1. How to use this log

- One entry per decision; IDs never change.
- **Status:** `Proposed` → `Accepted` → (`Superseded by Dxx` | `Deprecated`).
- A decision is revisited only with new evidence (e.g. evaluation results) and the change is recorded as a new entry that supersedes the old one.
- Each entry should be readable on its own in an interview: *what was the problem, what did you choose, what did you give up?*

## 2. Index

| ID | Decision | Area | Status |
| --- | --- | --- | --- |
| D1 | Rolling 14-day baseline with z-score, ratio in alert text | Detection | Accepted (threshold default changed by D24) |
| D2 | Robust median/MAD method as a setting | Detection | Accepted |
| D3 | Exclude the scored day and earlier flagged days from baselines (cap 3) | Detection | Accepted |
| D4 | Minimum-volume rules per metric | Detection | Accepted |
| D5 | Re-ingest a 3-day lookback window every run | Ingestion | Accepted |
| D6 | Idempotent upserts keyed on natural keys | Data | Accepted |
| D7 | Money as integer micros | Data | Accepted |
| D8 | Ratio metrics calculated in a view, never stored | Data | Accepted |
| D9 | Anomalies unique per campaign-day-metric; one grouped alert per campaign-day | Alerts | Accepted (revises the earlier "one alert per metric") |
| D10 | Batch jobs separate from the web API | Architecture | Accepted |
| D11 | FastAPI + Pydantic in a modular monolith | Architecture | Accepted |
| D12 | Pluggable source adapters | Architecture | Accepted |
| D13 | Gap-fill zero rows only after a successful fetch | Ingestion | Accepted |
| D14 | Google Ads access via Cloud project + OAuth2; no developer token | Integration | Accepted |
| D15 | Conversion lag of 2 days for general conversion checks; zero-conversion rule next morning | Detection | Accepted |
| D16 | One daily pipeline job (ingest → detect → notify) | Operations | Accepted |
| D17 | Angular signals and standalone components; no global store library | Frontend | Accepted |
| D18 | JWT access token in memory + rotating refresh token cookie; argon2id | Security | Accepted |
| D19 | RFC 9457 problem-details errors | API | Accepted |
| D20 | PostgreSQL advisory locks for job concurrency | Operations | Accepted |
| D21 | SearchStream for daily metric reports | Integration | Accepted |
| D22 | Synthetic, manifest-described data as the primary evaluation set | Evaluation | Accepted |
| D23 | Email goes only to the addresses in `email_recipients`; linked users get in-app notifications only | Alerts | Accepted |
| D24 | Default threshold 3.5 (was 3.0), from the evaluation | Detection | Accepted |
| D25 | Same-weekday baseline deferred to v1.1 | Detection | Accepted |
| D26 | CPA and CVR are evidence only: they never open an alert, raise severity or lead a headline (closes OD6) | Alerts | Accepted |
| OD1 | Database hosting | Deployment | **Closed** — external managed PostgreSQL on a free tier (Neon), TLS required (PR-23), see [OD1](#od1--database-hosting-decide-by-m7) |
| OD2 | Email provider | Alerts | **Closed** — plain SMTP, provider chosen by configuration (PR-20), see [OD2](#od2--email-provider-decide-by-m5) |
| OD3 | Chart library | Frontend | **Closed** — Chart.js 4 (PR-15), see [OD3](#od3--chart-library-decide-by-m4) |
| OD4 | Frontend hosting | Deployment | **Closed** — nginx container on Cloud Run (PR-23), see [OD4](#od4--frontend-hosting-decide-by-m7) |
| OD5 | Public dataset for second evaluation set | Evaluation | **Open** — decide by M2 |
| OD6 | Severity of conversion-ratio metrics (cpa, cvr) at low conversion counts | Detection | **Closed** — decided in PR-25: evidence only, see [D26](#d26--cpa-and-cvr-are-evidence-only) |
| OD7 | Synthetic `conversion_value` has no lag snapshots (only `conv_revealed_d0..d3` for conversions), so value and conversions disagree on recent days; decide whether the generator should lag value too (related, not open: the `d2`/`d3` effect on stored conversions is recorded under D5) | Evaluation | **Open** — note only, not scheduled |

---

## 3. Decisions

### D1 — Rolling 14-day baseline with z-score
- **Date:** 2026-12-17 · **Status:** Accepted (threshold default changed to 3.5 by [D24](#d24--default-threshold-35))
- **Context:** Need a per-campaign sense of "normal" that a non-technical user can understand and a reviewer can verify.
- **Options:** (a) fixed thresholds per campaign; (b) rolling mean ± k·σ (z-score); (c) forecasting models (Prophet, ARIMA); (d) Isolation Forest / multivariate ML.
- **Decision:** (b) with W = 14 days, threshold 3; alert text uses the ratio ("3.2× the average"), statistics go in details.
- **Consequences:** + explainable, no training, works after 7 days, cheap. − sensitive to outliers (→ D2), ignores weekly seasonality (→ R4), assumes rough stability.
- **Links:** FR-07, FR-08, [detection-method](../detection/detection-method.md).

### D2 — Median/MAD as an option
- **Context:** One unflagged spike in the baseline can hide the next one (worked example 2 in the detection method).
- **Options:** trimmed mean; winsorising; median/MAD.
- **Decision:** median + 1.4826·MAD as method `mad`, selectable per account; both methods compared in evaluation.
- **Consequences:** + robust; same z-like scale. − MAD = 0 on very flat data (handled by the floor); slightly harder to explain ("usual level" wording).

### D3 — Exclude the scored day and flagged days (cap 3)
- **Context:** A spike in the baseline raises tomorrow's normal; but excluding every flagged day forever would never accept a permanent change.
- **Decision:** baseline = up to W clean days before the target; skip at most 3 flagged days, re-admitting older ones.
- **Consequences:** + repeats are caught; + permanent changes fade into the new normal. − a few days of repeat alerts after a planned change (mitigated by mute, FR-21).

### D4 — Minimum-volume rules
- **Context:** Ratios on tiny counts swing wildly.
- **Decision:** per-metric thresholds on baseline averages (e.g. CVR only if ≥ 30 clicks/day and ≥ 2 conversions/day), configurable.
- **Consequences:** + far fewer meaningless alerts. − small campaigns get less coverage (volume metrics still checked).

### D5 — 3-day lookback re-ingest
- **Context:** Ad platforms credit conversions late; yesterday's numbers change.
- **Options:** pull yesterday only; pull a lookback window; pull everything daily.
- **Decision:** re-fetch the last 3 days each run (configurable 1–14).
- **Consequences:** + corrections flow in; + backfill uses the same code. − 3× rows fetched (trivial at this scale); requires revision tracking and re-scoring (FR-05, FR-07 rule 6).
- **Consequence of the window length (synthetic replay):** with `lag_profile: [0.70, 0.20, 0.07, 0.03]` the CSV reveals a day's final value at `d3`, i.e. four days after the date, but the 3-day lookback only covers lags 0–2. Ingest therefore last sees a day at its `d2` snapshot, so stored conversions for settled days are about 97% of the final value (`d3` is the 3% tail); this is by design, not a defect. Detection is unaffected because every settled day sits at the same share, and scaling a metric by one positive factor does not change its z-score or flag ([detection-method §9, properties](../detection/detection-method.md#9-pseudocode--score_campaign)), unless an absolute floor is the binding spread (possible at very low conversion counts). Dashboards show conversions as the platform reported them within the lookback. Conversion value has no lag snapshots and stays final (see OD7).

### D6 — Idempotent upserts on natural keys
- **Decision:** `INSERT … ON CONFLICT … DO UPDATE … WHERE … IS DISTINCT FROM …` on `(campaign_id, metric_date)`; similar keys for anomalies, alerts and notifications.
- **Consequences:** + safe re-runs and retries (NFR-02); + unchanged rows are no-ops. − slightly more complex SQL.

### D7 — Money as integer micros
- **Decision:** `BIGINT` micros, matching the Google Ads `cost_micros` field; formatting only at the edges.
- **Consequences:** + no floating-point rounding; + no conversion for the main source. − must remember to convert CSV money once (done in the adapter).

### D8 — Ratios calculated, never stored
- **Decision:** `v_campaign_daily` computes CTR, CPC, CVR, CPA, ROAS with `NULLIF` guards.
- **Consequences:** + one source of truth; + no stale values after revisions. − computed on every read (cheap at this scale).

### D9 — Grouped alerts per campaign-day
- **Date:** 2026-12-17 · **Status:** Accepted (revises the first draft, which grouped per campaign-metric-day)
- **Context:** A budget typo moves cost, clicks and CPC together; three alerts for one incident annoy users (persona P2).
- **Decision:** anomalies unique on `(campaign, date, metric)`; alerts unique on `(campaign, date)` with severity = max; re-notify only if severity increases.
- **Consequences:** + one message per incident; + idempotent notifications. − headline must pick one metric (priority order in the alert spec).

### D10 — Jobs separate from the API
- **Decision:** ingest/detect/notify run as a Cloud Run **job**, not as background tasks in the web server.
- **Consequences:** + API stays responsive and can scale to zero; + jobs retry independently. − two deployable units from one image.

### D11 — FastAPI + Pydantic, modular monolith
- **Options:** FastAPI; Django REST Framework; Node/Express; microservices.
- **Decision:** FastAPI with Pydantic models in one Python package with enforced module boundaries (import-linter).
- **Consequences:** + typed models and OpenAPI for free; + same language as detection and data code; + one codebase to deploy. − fewer batteries included than Django (auth built by hand, carefully).

### D12 — Pluggable source adapters
- **Decision:** `SourceAdapter` protocol with `GoogleAdsSource` and `CsvDatasetSource`; everything downstream is source-agnostic.
- **Consequences:** + demo and evaluation on datasets while the API path is proven separately; + future platforms are additive. − a common row format must be maintained.

### D13 — Gap-fill only after a successful fetch
- **Context:** The Google Ads API omits all-zero rows when segmenting by date; a stopped campaign would look like "no data".
- **Decision:** after a `succeeded` fetch, insert zero rows (`is_filled = true`) for enabled campaigns from their first active day; never after failed/partial fetches.
- **Consequences:** + total outages are detected (F5, F7); + unknown never becomes zero. − requires tracking `first_active_date` and status-change dates.

### D14 — Cloud-project access + OAuth2, no developer token
- **Context:** Google sunset developer tokens on 9 Sep 2026; access levels now belong to Google Cloud projects, and the API ignores developer tokens (a future major version will reject them).
- **Decision:** enable the API in a Cloud project (Test access), use OAuth2 refresh-token flow with a login customer ID; do not send a developer token.
- **Consequences:** + simpler setup; + future-proof. − many online examples are outdated (documented in troubleshooting).

### D15 — Conversion lag + next-morning zero-conversion rule
- **Context:** Scoring conversions the next morning creates false drops; waiting delays the most expensive failure (broken tag).
- **Decision:** general conversion checks run 2 days late (configurable); a dedicated zero-conversion rule (baseline ≥ 3/day, clicks ≥ 50% of normal) runs the next morning.
- **Consequences:** + fast where it matters, quiet elsewhere. − partial conversion drops are reported 2 days later; the zero rule can fire by chance at low baselines (worded "may be").

### D16 — Single daily pipeline job
- **Decision:** one scheduled Cloud Run job runs ingest → detect → notify in order; separate CLI commands remain for manual work.
- **Consequences:** + ordering guaranteed without cross-job coordination; + one run ID for the day. − a failure in ingest for one account doesn't stop others, but the whole pipeline shares one timeout (30 min, ample).

### D17 — Angular signals, no store library
- **Decision:** standalone components, signals for state, services for shared state; no NgRx in v1.
- **Consequences:** + less boilerplate; + modern Angular idioms. − if state grows complex, a store may be needed later.

### D18 — Token design
- **Decision:** 15-minute JWT access token held in memory; 7-day opaque refresh token in an `HttpOnly`, `Secure`, `SameSite=Strict` cookie, rotated on each use, stored hashed, with family revocation on reuse; argon2id password hashing.
- **Consequences:** + XSS can't read the refresh token; + stolen refresh tokens are detectable. − more moving parts than a single long-lived token.

### D19 — RFC 9457 problem details
- **Decision:** all errors as `application/problem+json` with a stable `code` and `request_id`.
- **Consequences:** + consistent frontend error handling; + standard format. − slightly more verbose responses.

### D20 — Advisory locks for concurrency
- **Decision:** `pg_try_advisory_lock` keyed on job type + account.
- **Consequences:** + no duplicate concurrent runs without extra infrastructure. − locks are per database session; code must release them in `finally`.

### D21 — SearchStream for daily reports
- **Context:** Search pages are fixed at 10,000 rows since API v19; SearchStream returns all rows in one call and is recommended for reports.
- **Decision:** SearchStream for metrics; library-paged Search only for small metadata queries; retry the whole stream on failure.
- **Consequences:** + simple, fast. − a mid-stream failure re-fetches everything (tiny here).

### D22 — Synthetic data as the primary evaluation set
- **Context:** Test accounts have no metrics; real data has no labels.
- **Decision:** manifest-described synthetic datasets with planted anomalies, multiple stress variants, and an optional public dataset (OD5).
- **Consequences:** + measurable precision/recall; + reproducible. − risk of optimistic results (R14), stated openly in the report.

### D23 — Who receives alert email
- **Context:** users are linked to accounts for access (they see its data and get in-app notifications); an email address is not necessarily a user (a shared inbox, an owner who never logs in).
- **Decision:** email goes only to the addresses in the account's `email_recipients`; users linked to the account get in-app notifications only. An empty list means no email (the default). The settings page says so next to the field and warns when email is on with an empty list; saving that is still allowed.
- **Consequences:** + no one is emailed by surprise, and recipients need not be users. − a linked user who wants email must also be listed; an account with email on and an empty list silently sends nothing, hence the warning.

---

### D24 — Default threshold 3.5
- **Date:** 2026-12-21 · **Status:** Accepted (supersedes the threshold in D1; window 14 and z-score unchanged)
- **Context:** The PR-25 evaluation ([report](../evaluation/evaluation-report.md)) replayed four labelled datasets over 36 settings. With CPA and CVR as evidence only (D26), threshold 3.0 gave a hold-out mean of 1.85 false alarms per campaign-month; threshold 3.5 gave 0.69.
- **Options:** keep 3.0; 3.5; MAD; window 28.
- **Decision:** A rule was fixed first: keep 3.0 only if C at 3.0 keeps the hold-out mean at or below 1.0. It did not (1.85), so the default is **3.5**. z-score beat MAD on every set; window 14 vs 28 is a small difference; `zero_conv_min_baseline` 3 vs 5 made no difference on these sets, so both are kept.
- **Consequences:** migration `20270310_0007_detection_defaults.py` sets the column default to 3.5 and moves accounts whose threshold was never changed by a user; chosen thresholds stay. Five locked-test lines changed (report §8). The 70% precision target is still not met (36% on `synthetic_v1`).
- **Links:** FR-26, D1, D2, D26, R14, R19.

### D25 — Same-weekday baseline deferred to v1.1
- **Date:** 2026-12-21 · **Status:** Accepted
- **Context:** The question from detection-method §12: do weekends need a baseline of the same weekday?
- **Decision:** Not in v1. The detector has no such baseline, so it could not be evaluated (variant D). On `synthetic_seasonal_v1` the volume metrics raised no false alarms at the old defaults, and at the new defaults the seasonal set has the fewest false alarms (0.30). Revisit in v1.1 if real data shows weekend false alarms.
- **Links:** detection-method §12, R4, evaluation report.

### D26 — CPA and CVR are evidence only
- **Date:** 2026-12-21 · **Status:** Accepted (closes OD6)
- **Context:** On the first run `cpa` and `cvr` matched a planted anomaly 3 times in 87 detections on `synthetic_v1` and 0 in 79 on the other sets, and raised critical alerts on ordinary count noise (R19).
- **Options:** (a) cap their severity at warning; (b) log scale; (c) critical only with an anomalous `conversions`; (d) raise `min_conversions`; (e) never alert on their own.
- **Decision:** (e). A `cpa` or `cvr` anomaly is stored and shown on the alert as evidence, but only when `cost`, `clicks`, `impressions` or `conversions` is also anomalous on the same campaign-day. It never opens an alert, never raises severity, never leads the headline and never sends a notification. `cpc` and `ctr` are unchanged. The zero-conversion rule is unchanged.
- **Consequences:** + hold-out precision 33% vs 10%, false alarms 0.69 vs 2.90 (with threshold 3.5). − A conversion-efficiency drop with normal volumes is not alerted (it cost anomaly A06, major recall 86% on `synthetic_v1`). Candidate v1.1 fix: count-aware tests for ratio metrics.
- **Links:** OD6, R19, FR-19, evaluation report §7.

## 4. Open decisions

### OD1 — Database hosting (decide by M7)
| Option | Pros | Cons |
| --- | --- | --- |
| Cloud SQL for PostgreSQL | Native to Google Cloud; Cloud SQL connector; backups | Always-on instance cost; no scale-to-zero |
| External managed Postgres with a free tier | Low or no cost at demo size | Another vendor; latency from Cloud Run; free-tier limits change |
| Postgres in a VM | Full control | Ops burden; not managed |

**Decide using:** current pricing pages checked at the time, connection limits, TLS support, backup options. Record the numbers used.

**Decision (PR-23, checked 2026-12-20): OD1 closed — an external managed PostgreSQL on a free tier (Neon), connected over TLS (`sslmode=require` in `DATABASE_URL`). Cloud SQL stays the documented upgrade path.**

| Criterion | Neon free plan (chosen) | Cloud SQL, `db-f1-micro` |
| --- | --- | --- |
| Cost at demo size | $0/month; 100 CU-hours per project per month, scales to zero after 5 minutes idle | $0.0105/hour while running, about $7.7/month for 730 hours (US-region price), plus storage at $0.000232877 per GiB-hour (about $0.17 per GiB-month); the instance is not on a free tier |
| Scale to zero | Yes (first request after idle waits for compute to wake) | No (always on while the activation policy is ALWAYS) |
| TLS | Yes | Yes |
| Latency from Cloud Run | Internet round trip; fine for a daily job and a small dashboard | Same region, lower |
| Risk | Free-tier limits can change (R15) | Cost, not limits |

Numbers and sources are in [cost-and-quotas](../deployment/cost-and-quotas.md). The code only needs a PostgreSQL 16+ URL, so moving to Cloud SQL later is a change of `DATABASE_URL` (and a connector or private IP), not of code. The role split is the same on any host: a migrator role with DDL rights (secret `DATABASE_URL_MIGRATOR`, used only by the migrate job) and an app role that reads and writes rows (secret `DATABASE_URL`).

### OD2 — Email provider (decide by M5)
Options: a transactional email API (free tier), or SMTP from an existing mailbox with an app password. **Criteria:** deliverability, free quota vs demo volume, API simplicity, no domain verification blockers. Locally, mailpit is used regardless.

**Decision (PR-20): OD2 closed — plain SMTP (Python `smtplib`), configured only through `MAIL_*` environment variables.**

| Criterion | SMTP (chosen) | Transactional HTTP API |
| --- | --- | --- |
| Code paths | One: the same `SmtpMailer` talks to Mailpit locally and to any real server in the cloud | A second `ApiMailer` for the cloud next to SMTP for Mailpit, so the cloud path would never be exercised locally |
| Dependencies | None (standard library) | A vendor SDK or HTTP client, plus an API key to manage |
| Provider lock-in | None: any provider's SMTP relay, or a mailbox with an app password, works by changing five variables | Tied to one vendor's payload format |
| Domain verification | Not needed for a mailbox with an app password; a relay needs it only if it is chosen | Usually required before sending |
| Deliverability / free quota | Decided by the SMTP server picked at deployment (PR-27); not a property of the code | Same |

The code keeps the choice open on purpose: `MAIL_HOST`, `MAIL_PORT`, `MAIL_USERNAME`, `MAIL_PASSWORD` and `MAIL_USE_TLS` select the server, and the `Mailer` protocol (`alerts/mailer.py`) lets an `ApiMailer` be added later without touching the notify job. The concrete SMTP server, its quota and its deliverability check are recorded here when the cloud environment is set up. In-app notifications stay the primary channel (R8): a failed email never blocks them.

**Delivery rules decided with it:** up to 3 attempts with a wait of `base` then `2 × base` seconds in between (`MAIL_RETRY_BASE_SECONDS`, default 2); a unique key `(alert, channel, recipient, severity)` makes a repeat run send nothing; a severity increase is a new key and gives an `Update:` email; a failed email is stored as `failed` with its attempts and error and counted in `job_runs.notifications_failed`, and the notify run (and so the pipeline run) finishes `partial`, not `failed`, because the in-app notification went out. The demo replay stops only on `failed`.

### OD3 — Chart library (decide by M4)
Options: ECharts (via an Angular wrapper), Chart.js (via a wrapper), D3 (hand-built). **Criteria:** shaded band + markers, keyboard/screen-reader support or easy table fallback, bundle size, Angular-version compatibility, licence. The `TrendChartComponent` wrapper keeps the choice swappable.

**Decision (PR-15): OD3 closed — Chart.js 4 (`chart.js`), used directly with no Angular wrapper.**

| Criterion | Chart.js 4 | ECharts 6 | D3 |
| --- | --- | --- | --- |
| Shaded band + markers | Yes: two datasets with `fill: '-1'` give the band; per-point `pointStyle`/colour give distinct anomaly shapes; `spanGaps: false` leaves gaps | Yes (stacked areas, `markPoint`) | Hand-built |
| Accessibility | Canvas only, so the accessible parts are ours: `role="img"` + summary label, a button list of anomalies, and a table view of the same data (same for the other options) | Same, plus a built-in aria option | Hand-built |
| Bundle size | Tree-shaken: about 187 kB raw / 57 kB transferred for the whole lazy campaign chunk | Several times larger even tree-shaken | Small per module, but much code to write |
| Angular compatibility | No wrapper needed, so nothing to lag behind Angular majors | Wrapper packages trail Angular majors | No wrapper needed |
| Licence | MIT | Apache-2.0 | ISC |

**Bundle impact:** the library lives in the lazy `campaign` route chunk; the initial bundle is unchanged. **Swappability:** only `chart-adapter.ts` imports the library (checked by `scripts/verify/pr-15.sh`).

### OD4 — Frontend hosting (decide by M7)
Options: nginx container on Cloud Run (same platform, CSP headers under control) or a static hosting service (CDN, simpler). **Criteria:** cost, custom headers support, same-origin API routing.

**Decision (PR-23): OD4 closed — nginx container on Cloud Run (`anometrics-web`).**

| Criterion | nginx on Cloud Run (chosen) | Static hosting / CDN |
| --- | --- | --- |
| Cost | Scale to zero, inside the Cloud Run free tier at demo traffic | Usually free, but a second vendor |
| Custom headers | Full control: CSP, HSTS, `nosniff`, `Referrer-Policy` in `deploy/nginx.conf` | Depends on the host; often limited |
| Same-origin API routing | `location /api/` proxies to the API service, so cookies and CORS stay simple | Needs rewrite rules or a second origin (CORS, cross-site cookie) |
| Moving parts | One more image to build, same pipeline as the API | None |

**Consequence:** a cold start of the web service adds a short delay on the first page view after idle; set `minScale` to 1 if that matters (cost in the cost document).

### OD5 — Public dataset (decide by M2)
Run spike AN-032 against criteria C1–C7 in [data-sources §4.1](../data/data-sources.md#41-selection-criteria). If none qualifies, record "synthetic only" and its limitation.

### OD6 — Severity of conversion-ratio metrics (`cpa`, `cvr`) at low conversion counts (**closed in PR-25: D26**)
**Evidence (PR-10, `synthetic_mini` replayed day by day):** 3 of the 8 critical alerts are CPA spikes on **settled** data (scored at `as_of − 1 − lag` or later, so not a lag artefact), on campaigns with no planted anomaly: Search - Generic 25 Jan (CPA 949 vs 270), Search - Classes 29 Jan (544 vs 238) and Search - Trials 30 Jan (876 vs 311). Conversions fell to 3–8 against a usual 13–18. The conversions drop itself is far less extreme than the CPA z-score (≥ 6, so critical) suggests: with few conversions the CPA baseline spread is small and the ratio amplifies ordinary count noise.

| Option | Idea | Risk |
| --- | --- | --- |
| (a) | Cap `cpa`/`cvr` severity at `warning` | May under-rate a real CPA blow-up |
| (b) | Score `cpa`/`cvr` on a log scale | Changes the maths in detection-method §5; needs re-validation |
| (c) | `cpa` is critical only if `conversions` is also anomalous | Conversions can stay normal while cost explodes (then `cost` already flags it) |
| (d) | Raise `min_conversions` for `cvr`/`cpa` | Hides small campaigns' ratios entirely (see R5) |

**Decision (PR-25):** option (e), see [D26](#d26--cpa-and-cvr-are-evidence-only): CPA and CVR never open or raise an alert on their own.

**Decide using:** per-metric precision and severity agreement from the PR-25 evaluation across all synthetic sets (the report must break precision down by metric). Related risk: R19.

## 5. Decisions to be made from evaluation (M8)

| Question | Evidence | Result entry |
| --- | --- | --- |
| Default method (`zscore` vs `mad`) | Grid results across all synthetic sets | New entry superseding part of D1/D2 |
| Default window and threshold | Precision/recall trade-off table | New entry |
| `zero_conv_min_baseline` 3 vs 5 | False zero-conversion alerts vs missed `zero_out` labels | New entry |
| Severity of `cpa`/`cvr` at low conversion counts (OD6) | Per-metric precision and severity agreement | New entry closing OD6 |
| Need for same-weekday baseline | False alarms on `synthetic_seasonal_v1` | New entry (v1 or v1.1) |

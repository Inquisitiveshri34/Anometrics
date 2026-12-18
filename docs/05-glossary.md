# Anometrics — Glossary

> Every term used across the Anometrics docs, explained from scratch. Terms are grouped by topic and listed alphabetically inside each group. Where a term has a formula, the formula is given.

| Field | Value |
| --- | --- |
| Document | `docs/05-glossary.md` |
| Version | 0.1 (draft) |
| Author | Diya Shrivastava |
| Last updated | 2026-12-17 |

---

## 1. Advertising terms

| Term | Meaning | Formula / example |
| --- | --- | --- |
| **Ad account (customer account)** | One advertiser's account on an ad platform. In the Google Ads API it is called a **customer** and has a 10-digit **customer ID** (written 123-456-7890 in the UI, sent without dashes in the API). | — |
| **Attribution / conversion lag** | The delay between a click and the conversion being credited to that click. Conversions for "yesterday" can keep arriving for several days. | Why Anometrics re-ingests the last 3 days |
| **Bid** | The most an advertiser is willing to pay for a click (or an impression, depending on the strategy). | — |
| **Bidding strategy** | Rules (manual or automated) that set bids. Automated strategies use conversion data to decide bids. | — |
| **Budget (daily budget)** | The average amount a campaign is allowed to spend per day. Actual daily spend can be above or below it on a given day. | — |
| **Campaign** | A group of ads sharing a budget, targeting and bidding strategy. **Anometrics works at campaign level.** | — |
| **Click** | A user clicking an ad. | — |
| **Conversion** | A valuable action after a click (purchase, sign-up, lead), reported by a **conversion tag**. Can be fractional in Google Ads because of attribution models. | — |
| **Conversion tag** | Code on the advertiser's website that tells the ad platform a conversion happened. If it breaks, conversions drop to zero even though sales may continue. | — |
| **Conversion value** | The money value assigned to conversions (e.g. order value). | — |
| **Cost / spend** | Money charged by the ad platform. | — |
| **CPA (cost per acquisition)** | Average cost of one conversion. | CPA = cost ÷ conversions |
| **CPC (cost per click)** | Average cost of one click. | CPC = cost ÷ clicks |
| **CTR (click-through rate)** | Share of impressions that became clicks. | CTR = clicks ÷ impressions |
| **CVR (conversion rate)** | Share of clicks that became conversions. | CVR = conversions ÷ clicks |
| **GAQL (Google Ads Query Language)** | SQL-like language used to request data from the Google Ads API, e.g. `SELECT campaign.id, metrics.clicks FROM campaign WHERE segments.date = '2026-12-16'`. | — |
| **Impression** | One showing of an ad. | — |
| **Manager account (MCC)** | A Google Ads account that manages other accounts. Test accounts live under a **test manager account**. | — |
| **Micros** | Google Ads money unit: one millionth of the currency unit. | ₹12.50 = 12,500,000 micros |
| **ROAS (return on ad spend)** | Conversion value earned per unit of cost. Not used in v1 alerts; shown on dashboard as optional. | ROAS = conversion value ÷ cost |
| **Test account** | A Google Ads account under a test manager account. It cannot serve ads, so it has **no impressions or metrics**. Used to test API calls safely. | — |

## 2. Detection and statistics terms

| Term | Meaning | Formula / example |
| --- | --- | --- |
| **Anomaly** | A day where a campaign's metric is far from its normal range by the rules in [detection-method](detection/detection-method.md). | — |
| **Baseline** | The "normal" value for a campaign and metric, computed from recent past days. | Mean or median of the last *W* clean days |
| **Baseline window (W)** | How many past days form the baseline. Default 14. | Days *t−W … t−1*, skipping flagged days |
| **Clean day** | A past day that was not itself flagged as an anomaly, so it can be used in the baseline. | — |
| **Detection delay** | Days between the anomaly's date and the first alert about it. | Target: 0–1 day |
| **Direction** | Whether the value is above (**spike**) or below (**drop**) the baseline. | — |
| **False negative (FN)** | A real (planted) anomaly that was not flagged. | — |
| **False positive (FP)** | A flag where nothing was actually wrong. | — |
| **MAD (median absolute deviation)** | A spread measure that ignores outliers better than standard deviation. | MAD = median(\|xᵢ − median(x)\|) |
| **Mean (μ)** | Average. | μ = Σxᵢ ÷ n |
| **Median** | Middle value after sorting. Unaffected by a single extreme value. | — |
| **Minimum-volume rule** | A rule that skips checks when the numbers are too small to be meaningful (e.g. CVR on 5 clicks). | e.g. skip CVR if baseline clicks < 30/day |
| **Precision** | Of everything flagged, the share that was real. | TP ÷ (TP + FP) |
| **Ratio (multiple)** | Observed value divided by baseline mean, used in alert text. | 12,400 ÷ 3,880 = 3.2× |
| **Recall** | Of all real anomalies, the share that was flagged. | TP ÷ (TP + FN) |
| **Robust z-score** | z-score using median and MAD instead of mean and standard deviation. The constant 0.6745 makes it comparable to a normal z-score. | z_r = 0.6745 × (x − median) ÷ MAD |
| **Seasonality (weekly)** | A repeating pattern by weekday, e.g. lower traffic on Sundays. | — |
| **Severity** | How serious an alert is: **info**, **warning** or **critical**. | Rules in [detection-method](detection/detection-method.md#6-severity) |
| **Standard deviation (σ)** | How spread out values are around the mean. | σ = √(Σ(xᵢ − μ)² ÷ (n − 1)) |
| **σ floor** | A minimum value used for σ so that a perfectly flat baseline does not cause division by zero or huge z-scores. | σ_eff = max(σ, floor) |
| **Threshold** | The z-score size above which a day is flagged. Default 3. | Flag if \|z\| ≥ 3 |
| **True positive (TP)** | A flag that matches a real (planted) anomaly. | — |
| **z-score** | How many standard deviations a value is from the mean. | z = (x − μ) ÷ σ |

## 3. Software and data engineering terms

| Term | Meaning |
| --- | --- |
| **Alembic** | Tool that manages database schema changes (migrations) for SQLAlchemy/PostgreSQL. |
| **Angular** | TypeScript front-end framework by Google used for the dashboard. |
| **Backfill** | Loading or re-processing historical dates on purpose (e.g. after a bug fix). |
| **Backoff (exponential, with jitter)** | Waiting longer after each failed retry (e.g. 2 s, 4 s, 8 s), plus a small random extra delay so many clients don't retry at the same moment. |
| **CI/CD** | Continuous integration (automatic lint and tests on every push) and continuous delivery/deployment (automatic build and release). |
| **Cloud Run (service / job)** | Google Cloud product that runs containers. A **service** answers web requests and scales to zero when idle; a **job** runs a container to completion (used for ingest and detect). |
| **Cloud Scheduler** | Google Cloud cron service that triggers the jobs on a schedule. |
| **Container / Docker** | A packaged, isolated runtime for an app and its dependencies. |
| **Data manifest** | A YAML file describing a dataset: source, licence, column mapping, date range, and planted anomalies. See [dataset-manifest-spec](data/dataset-manifest-spec.md). |
| **FastAPI** | Python web framework used for the backend REST API. |
| **Gap-filling** | Inserting zero-value rows for days where an active campaign returned no row (the Google Ads API omits all-zero rows when segmenting by date). |
| **Idempotent** | Running the same operation twice gives the same result as running it once. |
| **JWT (JSON Web Token)** | A signed token proving who the user is; sent with each API request. |
| **OAuth2 (refresh-token flow)** | Google's sign-in protocol for APIs. A long-lived **refresh token** is exchanged for short-lived **access tokens**. |
| **OpenAPI** | Standard description of a REST API; FastAPI generates it automatically. |
| **Pydantic** | Python library for data validation used by FastAPI for request and response models. |
| **Run ID** | Unique ID for one execution of a job, used to tie logs and database records together. |
| **Secret Manager** | Google Cloud service for storing secrets (passwords, OAuth tokens) outside the code. |
| **SearchStream / Search** | Google Ads API methods for running GAQL queries. Search returns pages of up to 10,000 rows; SearchStream streams the whole result in one call. |
| **Upsert** | Insert a row, or update it if a row with the same key already exists (`INSERT … ON CONFLICT … DO UPDATE` in PostgreSQL). |

## 4. Project-specific IDs used across the docs

| Prefix | Meaning | Defined in |
| --- | --- | --- |
| **FR-xx** | Functional requirement | [functional-requirements](requirements/functional-requirements.md) |
| **NFR-xx** | Non-functional requirement | [non-functional-requirements](requirements/non-functional-requirements.md) |
| **US-xx** | User story | [user-stories](requirements/user-stories.md) |
| **AC-xx.y** | Acceptance criterion *y* for user story *xx* | [acceptance-criteria](requirements/acceptance-criteria.md) |
| **P1–P3** | Personas | [personas](requirements/personas.md) |
| **E1–E8** | Epics | [user-stories](requirements/user-stories.md) |
| **D1, D2 …** (open decisions **OD1, OD2 …**) | Design decision | [decision-log](planning/decision-log.md) |
| **R1, R2 …** | Risk | [risk-register](planning/risk-register.md) |
| **AN-xxx** | Backlog item | [backlog](planning/backlog.md) |
| **M0–M8** | Milestone | [development-plan](planning/development-plan.md) |
| **F1–F8** | Failure mode | [03-problem-statement](03-problem-statement.md#21-failure-modes-this-project-targets) |

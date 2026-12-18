# Anometrics — Data Sources

> Where Anometrics gets its data, what each source can and cannot prove, how each is used for development, demo and evaluation, and the rules for choosing and handling any dataset.

| Field | Value |
| --- | --- |
| Document | `docs/data/data-sources.md` |
| Version | 0.1 (draft) |
| Author | Diya Shrivastava |
| Last updated | 2026-12-17 |
| Related | [google-ads-integration](google-ads-integration.md) · [dataset-manifest-spec](dataset-manifest-spec.md) · [detection-method](../detection/detection-method.md) |

---

## 1. The key fact that shapes everything

Google Ads **test accounts cannot serve ads**, so they have **no impressions, clicks, cost or conversions**. Google's own forum answers confirm that test accounts don't generate performance metrics, and when a report is segmented by date, rows whose selected metrics are all zero are not returned at all.

Consequences:
- The Google Ads path can prove **integration** (OAuth2, account and campaign listing, GAQL queries, streaming, error handling, quotas), but it will return **no metric rows** from a test account.
- Detection, alerts and the dashboard must be demonstrated and evaluated on **datasets with real-looking numbers and known anomalies**.
- The ingest pipeline must treat "no rows" carefully: for an enabled campaign after a **successful** fetch, no row means **zero** (gap-filling, FR-17); after a failed fetch it means **unknown**.

---

## 2. Source overview

| # | Source | Data realism | Ground truth (known anomalies) | Proves | Used for | Priority |
| --- | --- | --- | --- | --- | --- | --- |
| S1 | **Synthetic generator** (`anometrics data generate`) | Controlled: trends, weekly cycles, noise, conversion lag | **Yes** — exact labels | Detection quality, alert wording, dashboard, end-to-end pipeline | Development, tests, evaluation, live demo | **Primary** |
| S2 | **Public ads dataset** (to be shortlisted, OD5) | Real-world patterns | Partial — only anomalies injected on top | Robustness on real noise | Second evaluation set | Secondary |
| S3 | **Google Ads API — test account** | None (no metrics) | — | Integration, auth, errors, quotas | Integration testing, demo of "connect account" | Required for API path |
| S4 | **Google Ads API — production account** (optional) | Real | No | Real-world behaviour | Only with the owner's written permission, read-only, Explorer access or above | Optional |

---

## 3. S1 — Synthetic generator

### 3.1 Why synthetic data is the primary source
- **Labels:** we know exactly which days are anomalous, so precision and recall can be computed.
- **Control:** each realism feature (seasonality, trend, noise, lag) can be switched on to see its effect.
- **Privacy:** no real company's data is shown in a public demo.
- **Reproducibility:** a seed makes every dataset byte-for-byte repeatable (AC-28.1).

### 3.2 Generative model (per campaign, per day)

| Component | Model | Parameters (from manifest) |
| --- | --- | --- |
| Base impressions | `I_t = base_impr × trend_t × weekday_t × noise_t` | `base_impressions`, trend % per 30 days, weekday multipliers, noise CV |
| Clicks | `C_t ~ Binomial(I_t, ctr_t)` where `ctr_t = base_ctr × small noise` | `base_ctr` |
| Cost | `Cost_t = C_t × cpc_t`, `cpc_t = base_cpc × lognormal noise` | `base_cpc`, `cpc_noise_sd` |
| Conversions | `Conv_t ~ Binomial(C_t, cvr_t)` | `base_cvr` |
| Conversion value | `Value_t = Conv_t × aov × lognormal noise` | `avg_order_value` |
| Conversion lag | Each day's conversions are revealed over 0–3 days (e.g. 70% / 20% / 7% / 3%) | `lag_profile` |
| Budget cap | Cost capped near `daily_budget × 2` | `daily_budget` |

The lag profile matters: when the dataset is replayed day by day, recent days show **fewer conversions** than their final value, exactly like the real API. This exercises the lookback re-ingest (FR-05) and the conversion lag (FR-07).

### 3.3 Planned datasets

| Dataset ID | Purpose | Shape |
| --- | --- | --- |
| `synthetic_v1` | Main evaluation and demo | 3 accounts, 12 campaigns, 120 days, weekly seasonality, ~15 planted anomalies of all types |
| `synthetic_seasonal_v1` | Stress test for weekday effects | Strong weekend dips (−40%), few anomalies — measures false alarms |
| `synthetic_small_v1` | Low-volume behaviour | Campaigns with 5–30 clicks/day — checks minimum-volume rules |
| `synthetic_shift_v1` | Persistent changes | Planned budget doublings — checks the exclusion cap and alert fade-out |
| `demo_live` | Public demo | Same generator, rolling dates ending yesterday, so the live demo always has fresh data |

Manifest format: [dataset-manifest-spec](dataset-manifest-spec.md).

---

## 4. S2 — Public ads dataset (open decision OD5)

### 4.1 Selection criteria

| # | Criterion | Why |
| --- | --- | --- |
| C1 | Daily granularity | Detection is daily |
| C2 | Campaign-level rows (campaign ID or name per row) | Matches the data model |
| C3 | At least impressions, clicks, cost; ideally conversions | Core metrics |
| C4 | At least 60 consecutive days per campaign | Baselines need history |
| C5 | Licence allows use in a public portfolio project (and redistribution of derived numbers, or at least of code that downloads it) | Legal and ethical use |
| C6 | No personal data | Privacy (NFR-16) |
| C7 | Clear origin (who published it, how collected) | Credibility |

### 4.2 How it will be used
1. Record the dataset in a manifest with `source: public`, its licence and URL.
2. Map its columns with `column_map`; convert currency if needed.
3. Use it **as-is** to measure false alarms on real noise (no labels → only unmatched alerts and reviewer judgement).
4. Optionally inject labelled anomalies on top (`scripts/inject.py`) to measure recall on real backgrounds.
5. Never commit the raw file; commit the manifest and a download script.

If no dataset meets C1–C5, the project proceeds with synthetic data only and says so in the evaluation report.

---

## 5. S3 — Google Ads API (test account)

| Aspect | Detail |
| --- | --- |
| Access | Google Cloud project with the Google Ads API enabled → **Test access** (test accounts only; 15,000 operations/day) |
| Accounts | A **test manager account** (created with a Google account not linked to any production manager) and a **test client account** under it, with a few campaigns created in the UI |
| What it returns | Account metadata (name, currency, time zone), campaign list and statuses; **no metric rows** |
| What Anometrics proves with it | OAuth2 refresh-token flow, login-customer-id handling, GAQL query building, streaming, metadata sync (FR-23), error mapping, backoff, quota handling |
| How tests cover metrics | Recorded/fixture responses with metric rows replayed through the real adapter code (integration tests) |

Full integration design: [google-ads-integration](google-ads-integration.md).

## 6. S4 — Production account (optional)

Only if a real advertiser (for example, a family business) agrees **in writing**:
- Read-only reporting; no mutate calls exist in the code (DF-8).
- Their data stays private: not in the public demo, not in screenshots, not committed.
- Requires the Cloud project to have **Explorer** access (production accounts, 2,880 operations/day) or higher — more than enough for a daily pull of a few operations.
- The owner can revoke access at any time; the refresh token is deleted when the project ends.

---

## 7. Data handling rules (all sources)

| # | Rule |
| --- | --- |
| DH-1 | Raw data files are never committed. Manifests, generators and download scripts are. |
| DH-2 | Every dataset has a manifest with source, licence, date range, column map and checksum. |
| DH-3 | Only aggregated campaign-level metrics are stored (NFR-16). |
| DH-4 | Synthetic accounts and campaigns use invented names (e.g. "Décor Store", "Campaign X"); no real brands. |
| DH-5 | Evaluation results always state which dataset (ID + checksum) they came from. |
| DH-6 | Any production data requires written permission and is excluded from all public artefacts. |

## 8. Source × feature matrix

| Feature | S1 Synthetic | S2 Public | S3 Test account | S4 Production |
| --- | :---: | :---: | :---: | :---: |
| Ingest pipeline | ✓ | ✓ | ✓ (metadata only) | ✓ |
| Gap-filling logic | ✓ | ✓ | ✓ (correctly fills nothing) | ✓ |
| Detection evaluation (precision/recall) | ✓ | partial | — | — |
| False-alarm measurement on real noise | — | ✓ | — | ✓ |
| Live demo | ✓ | — | — | — |
| OAuth / API error handling | — | — | ✓ | ✓ |

Note on S3 and gap-filling: a test account returns no metric rows, so its campaigns never get a `first_active_date`. Gap-filling never starts before that date (FR-17 rule 3), so nothing is filled, and detection skips them with `INSUFFICIENT_HISTORY`. No alerts appear for test campaigns — the correct behaviour, and a useful integration check that "no data" is not mistaken for "a drop to zero".

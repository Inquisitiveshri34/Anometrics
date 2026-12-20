# Anometrics — Dataset Manifest Specification

> The format of the YAML **manifest** that describes every dataset Anometrics loads: where the data came from, its licence, how its columns map to the schema, how synthetic data is generated, which anomalies were planted (the ground truth for evaluation), how labels are matched to detections, how manifests are validated and versioned, and the CLI commands that use them.

| Field | Value |
| --- | --- |
| Document | `docs/data/dataset-manifest-spec.md` |
| Version | 0.1 (draft) · manifest schema version **1** |
| Author | Diya Shrivastava |
| Last updated | 2026-12-17 |
| Code | `backend/anometrics/sources/manifest.py`, `backend/anometrics/sources/csv_dataset.py`, `scripts/` |
| Related | [data-sources](data-sources.md) · [FR-04, FR-25, FR-26](../requirements/functional-requirements.md) · [detection-method](../detection/detection-method.md) |

---

## 1. Why a manifest

A CSV file alone doesn't say where it came from, what its columns mean, what currency it uses, or which days are supposed to be anomalies. Without that, results can't be reproduced or trusted. The manifest makes every dataset:

- **Explainable** — source, licence and description are written down.
- **Loadable** — column mapping, units and time zone are explicit.
- **Verifiable** — a checksum proves the file is the one described.
- **Reproducible** — synthetic datasets record the generator settings and seed.
- **Evaluable** — planted anomalies are the ground truth for precision and recall.

## 2. Files and folders

```
data/
├── README.md                     # how to (re)create every dataset
├── manifests/
│   ├── synthetic_v1.yaml
│   ├── synthetic_seasonal_v1.yaml
│   ├── synthetic_small_v1.yaml
│   ├── synthetic_shift_v1.yaml
│   └── public_<name>_v1.yaml     # if a public dataset is chosen (OD5)
├── raw/                          # NOT committed (.gitignore)
│   └── synthetic_v1.csv
└── labels/                       # NOT committed for public sets; committed for synthetic (small)
    └── synthetic_v1.labels.csv
```

**Path rule:** every path inside a manifest (`file.path`, `labels_file`) is relative to the manifest file's own folder, so `data/manifests/synthetic_v1.yaml` uses `file.path: ../raw/synthetic_v1.csv`.

Rule: manifests and labels for synthetic data are committed; raw CSVs never are (they are regenerated from the manifest + seed).

---

## 3. Top-level fields

| Field | Type | Required | Rules |
| --- | --- | --- | --- |
| `schema_version` | int | yes | Must be `1` |
| `dataset_id` | string | yes | `^[a-z0-9_]{3,64}$`; unique across manifests |
| `title` | string | yes | ≤ 120 chars |
| `description` | string | yes | What the dataset is for |
| `source` | enum | yes | `synthetic` · `public` · `google_ads_export` |
| `origin` | object | if `public` | `publisher`, `url`, `retrieved_on` (date), `citation` |
| `licence` | object | yes | `name` (e.g. `generated`, `CC-BY-4.0`), `url`, `allows_redistribution` (bool), `notes` |
| `file` | object | yes | `path` (relative to the manifest file's folder), `format` (`csv`), `delimiter` (default `,`), `encoding` (default `utf-8`), `header` (bool) |
| `checksum_sha256` | string | yes* | 64 hex chars. *For synthetic sets, written by the generator |
| `date_range` | object | yes | `start`, `end` (inclusive); `start ≤ end` |
|  | | | *Rolling form (synthetic manifests, PR-24):* `{rolling_days: N, end: yesterday}`: the range ends the day before the generation or load date and covers N days. Resolved with `data generate --today DATE` / `data validate --today DATE` (default: today) and with `--as-of` when the pipeline loads it; `generator.days` is set to N; the seed becomes `generator.seed` + the date's ordinal, so one day always gives one file. In `injected_anomalies`, `days_before_end: K` replaces `start` (start = end − K days). Example: `data/manifests/demo_live.yaml` |
| `timezone` | string | yes | IANA name; applies to all dates in the file |
| `currency` | string | yes | ISO 4217; money columns are in this currency's main unit |
| `money_unit` | enum | no | `units` (default) or `micros` |
| `column_map` | object | yes | See §4 |
| `accounts` | list | no | Optional names/time zones/currencies per account code if they differ from the defaults |
| `generator` | object | if `synthetic` | See §5 |
| `injected_anomalies` | list | no | See §6; required (may be empty) for datasets used in evaluation |
| `labels_file` | string | if anomalies listed | Path to the labels CSV (relative to the manifest file's folder) |
| `notes` | string | no | Free text |

## 4. `column_map`

Maps the CSV's column names to Anometrics fields.

| Anometrics field | Required | Type in CSV | Notes |
| --- | --- | --- | --- |
| `metric_date` | yes | date | Format given by `date_format` (default `%Y-%m-%d`) |
| `account_external_id` | yes | string | |
| `campaign_external_id` | yes | string | |
| `campaign_name` | no | string | Defaults to the ID |
| `campaign_status` | no | string | Defaults to `ENABLED` |
| `impressions` | yes | int ≥ 0 | |
| `clicks` | yes | int ≥ 0 | |
| `cost` | yes | number ≥ 0 | Converted to micros using `money_unit` |
| `conversions` | no | number ≥ 0 | Missing → 0 and conversion metrics skipped for that dataset |
| `conversion_value` | no | number ≥ 0 | Missing → 0 |

Extra CSV columns are ignored and listed as a warning.

```yaml
column_map:
  metric_date: date
  account_external_id: account
  campaign_external_id: campaign
  campaign_name: campaign_name
  impressions: impr
  clicks: clicks
  cost: spend
  conversions: conv
  conversion_value: revenue
date_format: "%Y-%m-%d"
```

---

## 5. `generator` block (synthetic datasets)

### 5.1 Fields

| Field | Type | Meaning |
| --- | --- | --- |
| `seed` | int | Random seed; same seed + same manifest → identical file |
| `days` | int | Number of days (must match `date_range`) |
| `accounts` | list | Each: `code`, `name`, `currency`, `timezone`, `campaigns` |
| `campaigns[]` | list | Each: `code`, `name`, `profile` (name of a profile below) or inline parameters |
| `profiles` | map | Named parameter sets reused by campaigns |
| `weekday_multipliers` | list[7] | Mon…Sun multipliers on impressions (default all 1.0) |
| `lag_profile` | list | Share of each day's conversions revealed on day 0, 1, 2, 3…; must sum to 1 |

### 5.2 Profile parameters

| Parameter | Meaning | Example |
| --- | --- | --- |
| `base_impressions` | Average daily impressions | 12000 |
| `trend_pct_per_30d` | Growth (+) or decline (−) per 30 days | 5 |
| `noise_cv` | Day-to-day variation of impressions (coefficient of variation) | 0.12 |
| `base_ctr` | Click-through rate | 0.035 |
| `base_cpc` | Cost per click (currency units) | 9.5 |
| `cpc_noise_sd` | Log-normal sd of CPC | 0.08 |
| `base_cvr` | Conversion rate | 0.03 |
| `avg_order_value` | Average conversion value | 1800 |
| `daily_budget` | Budget; daily cost capped near 2× | 4000 |

### 5.3 Generation steps (per campaign, per day)
1. impressions = round(base × trend × weekday × lognormal(noise_cv))
2. clicks ~ Binomial(impressions, ctr × small noise)
3. cpc ~ base_cpc × lognormal(cpc_noise_sd); cost = clicks × cpc, capped at 2 × daily_budget
4. conversions ~ Binomial(clicks, cvr); value = conversions × aov × lognormal(0.2)
5. Apply injected anomalies (§6) in the order listed
6. Apply the lag profile to produce **as-of snapshots**: when the loader replays day *D*, conversions for days *D−k* show only the share revealed by then

Step 6 is stored as four extra columns in the CSV so that replay is deterministic; the loader picks the right one for the `--as-of` date:

| Column | Meaning |
| --- | --- |
| `conv_revealed_d0` | Conversions visible on the morning after the metric date (`--as-of` = date + 1) |
| `conv_revealed_d1` / `conv_revealed_d2` | Visible 1 and 2 days later |
| `conv_revealed_d3` | Final value (3 or more days later); always equals the `conversions` column |

Values are cumulative (`d0 ≤ d1 ≤ d2 ≤ d3`), written with 2 decimals; `d0…d2` are `conversions × cumulative share` of `lag_profile`, `d3` is exact. A `lag_profile` shorter than 4 entries reveals everything by its last entry; more than 4 entries is rejected.

> **Note — DB vs CSV.** The default 3-day lookback re-fetches lags 0–2 only, so ingest last sees a day at its `d2` snapshot; the `d3` tail (3% for `[0.70, 0.20, 0.07, 0.03]`) is outside the lookback by design. Stored conversions for settled days are therefore about 97% of the CSV's final `conversions` column, and the most recent days are lower still. Expect this gap when comparing the database with the CSV. Conversion value has no snapshots and matches the CSV exactly. See decision D5.

**Output format.** Rows are sorted by account, campaign, date. Columns follow `column_map` order (`date`, account, campaign, name, status, impressions, clicks, cost, conversions, value) followed by the four `conv_revealed_d*` columns. Impressions, clicks and conversions are integers; money has 2 decimals (or whole micros when `money_unit: micros`); lines end in `\n`. `anometrics data generate` creates the `file.path` and `labels_file` folders, then replaces the `checksum_sha256` line of the manifest in place, so comments and key order are untouched. Randomness comes only from `numpy.random.Generator(PCG64(seed))`, drawn campaign by campaign in manifest order.

---

## 6. `injected_anomalies`

### 6.1 Fields

| Field | Type | Required | Meaning |
| --- | --- | --- | --- |
| `id` | string | yes | Unique within the manifest, e.g. `A01` |
| `account` | string | yes | Account code |
| `campaign` | string | yes | Campaign code |
| `type` | enum | yes | See §6.2 |
| `start` | date | yes | First affected day |
| `duration_days` | int | no | Default 1 |
| `params` | object | type-specific | e.g. `factor` |
| `expected_metrics` | list | yes | Metrics a correct detector should flag (used for matching) |
| `expected_severity` | enum | no | `warning` / `critical`; used to check severity assignment |
| `note` | string | no | Human explanation |

### 6.2 Anomaly types

| Type | Simulates | Applied as | `params` | Typical `expected_metrics` |
| --- | --- | --- | --- | --- |
| `budget_spike` | F1 budget typo | Multiply impressions, clicks, cost (and conversions proportionally) by `factor` | `factor` (e.g. 3.2) | cost, clicks, impressions |
| `cpc_spike` | F2 bid change | Multiply CPC by `factor`; clicks unchanged → cost rises | `factor` | cpc, cost, cpa |
| `traffic_junk` | F4 invalid traffic | Multiply clicks by `factor`, conversions unchanged | `factor` | clicks, cvr, ctr |
| `ctr_drop` | F3 targeting expansion | Multiply impressions by `factor_impr`, clicks unchanged | `factor_impr` | impressions, ctr |
| `zero_out` | F5 tag broken | Set conversions and value to 0; clicks unchanged | — | conversions (rule `zero_conversion`) |
| `conv_drop` | F6 checkout issue (partial) | Multiply conversions by `factor` (< 1) | `factor` | conversions, cvr, cpa |
| `delivery_stop` | F7 paused/budget exhausted | Multiply impressions, clicks, cost, conversions by `factor` (≈ 0–0.1) | `factor` | cost, clicks, impressions |
| `level_shift` | Planned budget change (not a problem) | Multiply volume metrics by `factor` from `start` onward | `factor` | cost (first days only) — used to test fade-out |
| `gradual_drift` | F8 rising competition | CPC rises linearly by `pct_total` **percent** over `duration_days` (day *i* of *n*: × (1 + pct_total/100 × i/n)) | `pct_total` | cpc (may be missed; measures limits) |

### 6.2a Details fixed by the generator

- Injection runs **after** the budget cap, so spikes are not clipped. Clicks never exceed impressions.
- `budget_spike`, `delivery_stop` and `level_shift` scale impressions, clicks, cost, conversions and conversion value together. `conv_drop` scales conversions and their value. `zero_out` zeroes conversions and value (and every `conv_revealed_d*`). `traffic_junk` changes only clicks; `ctr_drop` only impressions; `cpc_spike` and `gradual_drift` only cost.
- A missing or non-numeric required `params` entry is an error (`GENERATOR_INVALID`), never a silent default.
- `level_shift` has no end: its label's `end_date` is the last day of the dataset (the evaluator counts only the first 2 days, §7.2).

### 6.3 Example

```yaml
schema_version: 1
dataset_id: synthetic_v1
title: Synthetic campaigns v1 (main evaluation set)
description: 3 accounts, 12 campaigns, 120 days with weekly seasonality and 15 planted anomalies.
source: synthetic
licence: { name: generated, url: null, allows_redistribution: true, notes: "Created by scripts/generate.py" }
file: { path: ../raw/synthetic_v1.csv, format: csv, delimiter: ",", encoding: utf-8, header: true }
checksum_sha256: "<written by generator>"
date_range: { start: 2026-01-01, end: 2026-04-30 }
timezone: Asia/Kolkata
currency: INR
money_unit: units
column_map:
  metric_date: date
  account_external_id: account
  campaign_external_id: campaign
  campaign_name: campaign_name
  impressions: impr
  clicks: clicks
  cost: spend
  conversions: conv
  conversion_value: revenue
generator:
  seed: 42
  days: 120
  weekday_multipliers: [1.0, 1.02, 1.03, 1.0, 0.97, 0.85, 0.80]
  lag_profile: [0.70, 0.20, 0.07, 0.03]
  profiles:
    search_mid: { base_impressions: 12000, trend_pct_per_30d: 3, noise_cv: 0.12,
                  base_ctr: 0.035, base_cpc: 9.5, cpc_noise_sd: 0.08,
                  base_cvr: 0.03, avg_order_value: 1800, daily_budget: 4000 }
    display_small: { base_impressions: 30000, trend_pct_per_30d: 0, noise_cv: 0.18,
                     base_ctr: 0.004, base_cpc: 6.0, cpc_noise_sd: 0.12,
                     base_cvr: 0.01, avg_order_value: 1500, daily_budget: 1200 }
  accounts:
    - code: ACC1
      name: Décor Store
      currency: INR
      timezone: Asia/Kolkata
      campaigns:
        - { code: C-01, name: "Search – Brand", profile: search_mid }
        - { code: C-03, name: "Campaign X", profile: search_mid }
        - { code: C-04, name: "Display – Remarketing", profile: display_small }
injected_anomalies:
  - { id: A01, account: ACC1, campaign: C-03, type: budget_spike, start: 2026-02-14,
      params: { factor: 3.2 }, expected_metrics: [cost, clicks, impressions],
      expected_severity: critical, note: "Budget typo" }
  - { id: A02, account: ACC1, campaign: C-01, type: zero_out, start: 2026-03-02,
      duration_days: 3, expected_metrics: [conversions], expected_severity: critical,
      note: "Tag removed in site deploy" }
  - { id: A03, account: ACC1, campaign: C-03, type: cpc_spike, start: 2026-04-05,
      params: { factor: 2.0 }, expected_metrics: [cpc, cost], expected_severity: warning }
labels_file: ../labels/synthetic_v1.labels.csv
```

(The full `synthetic_v1` manifest lists all 3 accounts, 12 campaigns and 15 anomalies.)

---

## 7. Labels file and matching rules

### 7.1 `labels.csv` format

Written by the generator, one row per anomaly × expected metric:

| Column | Example |
| --- | --- |
| `anomaly_id` | A01 |
| `account` | ACC1 |
| `campaign` | C-03 |
| `metric` | cost |
| `type` | budget_spike |
| `start_date` | 2026-02-14 |
| `end_date` | 2026-02-14 |
| `expected_severity` | critical |

### 7.2 Matching a detection to a label

A stored anomaly **matches** a label when:
1. same account and campaign, and
2. same metric (for `zero_out`, rule `zero_conversion` or metric `conversions`), and
3. detection `metric_date` ∈ [`start_date`, `end_date` + 1 day].

Counting:

| Outcome | Definition |
| --- | --- |
| **True positive (label level)** | A label with ≥ 1 matching detection |
| **False negative** | A label with no matching detection |
| **False positive** | A detection matching no label (computed per alert, after grouping, to reflect what users see) |
| **Detection delay** | (first matching detection's *run date* − label `start_date`) in days, where run date = the simulated "today" when it was raised |
| **Severity agreement** | Share of matched labels whose alert severity equals `expected_severity` |

Precision = TP alerts ÷ all alerts; recall = TP labels ÷ all labels. Labels of type `level_shift` count only their first 2 days; later alerts on the same shift are reported separately as "persistent-change alerts" to measure fade-out.

---

## 8. Validation

`anometrics data validate <manifest>` runs before every load (FR-04 rule 1).

| # | Check | Error code |
| --- | --- | --- |
| V1 | YAML parses; `schema_version` = 1 | `MANIFEST_PARSE` |
| V2 | Required fields present with correct types (JSON Schema) | `MANIFEST_SCHEMA` |
| V3 | `timezone` is a valid IANA name; `currency` is ISO 4217 | `MANIFEST_VALUE` |
| V4 | `date_range.start ≤ end`; generator `days` matches range | `MANIFEST_VALUE` |
| V5 | File exists; checksum matches | `FILE_MISSING`, `CHECKSUM_MISMATCH` |
| V6 | All mapped columns exist in the CSV header | `COLUMN_MISSING` |
| V7 | Every row: date parses and is in range; numbers non-negative; IDs non-empty | `ROW_INVALID` (first 20 reported with line numbers) |
| V8 | No duplicate `(account, campaign, date)` rows | `ROW_DUPLICATE` |
| V9 | `injected_anomalies` reference existing accounts/campaigns and dates in range; IDs unique; `labels_file` is set when the list is non-empty (path `labels_file`; checked here, not in the JSON Schema, so validation reaches V9) | `ANOMALY_INVALID` |
| V10 | `lag_profile` sums to 1 (±0.001) | `MANIFEST_VALUE` |
| V11 | If `licence.allows_redistribution` is false, the resolved file path is under a `data/raw/` folder (ignored by Git) | `LICENCE_RULE` |

`anometrics data validate` prints `OK: <dataset_id> (<n> accounts, <m> campaigns, <r> rows)` and exits 0, or one line `<CODE> <path>: <message>` per issue and exits 1. Row problems (`ROW_INVALID`, `ROW_DUPLICATE`) name the 1-based file line (header = line 1). Errors are printed with a JSON-path-like location, e.g. `injected_anomalies[2].start: 2026-05-03 is after date_range.end 2026-04-30`.

## 9. Versioning

- A manifest is **immutable once results are published** from it. Any change → new `dataset_id` (`synthetic_v2`), new file, new checksum.
- `schema_version` increases only if the manifest format changes; the loader supports the current and previous version.
- Every evaluation result records `dataset_id` + `checksum_sha256` + git commit (FR-26 rules).

## 10. CLI commands

| Command | What it does | FR |
| --- | --- | --- |
| `anometrics data generate data/manifests/synthetic_v1.yaml` | Generates CSV + labels, writes checksum back into the manifest | FR-25 |
| `anometrics data validate data/manifests/synthetic_v1.yaml` | Runs §8 checks | FR-04 |
| `anometrics data inject --manifest public_x_v1.yaml --spec anomalies.yaml` | Adds labelled anomalies to a copy of a public dataset, producing a new manifest | FR-25 |
| `anometrics ingest --source dataset --manifest … [--as-of DATE]` | Loads rows up to the simulated today | FR-04 |
| `anometrics evaluate --manifest … --grid default` | Replays and scores (see [data-flow §4.2](../architecture/data-flow.md#42-evaluation-replay)) | FR-26 |

## 11. JSON Schema (excerpt)

The full schema lives at [`backend/anometrics/sources/manifest.schema.json`](../../backend/anometrics/sources/manifest.schema.json) (JSON Schema draft 2020-12) and is used by `validate`. YAML dates (`start: 2026-01-01`) are normalised to ISO strings before validation, so quoted and unquoted dates are both accepted.

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "title": "Anometrics dataset manifest v1",
  "type": "object",
  "required": ["schema_version", "dataset_id", "title", "description", "source",
               "licence", "file", "date_range", "timezone", "currency", "column_map"],
  "properties": {
    "schema_version": { "const": 1 },
    "dataset_id": { "type": "string", "pattern": "^[a-z0-9_]{3,64}$" },
    "source": { "enum": ["synthetic", "public", "google_ads_export"] },
    "checksum_sha256": { "type": "string", "pattern": "^[a-f0-9]{64}$" },
    "date_range": {
      "type": "object",
      "required": ["start", "end"],
      "properties": { "start": { "type": "string", "format": "date" },
                      "end":   { "type": "string", "format": "date" } }
    },
    "injected_anomalies": {
      "type": "array",
      "items": {
        "type": "object",
        "required": ["id", "account", "campaign", "type", "start", "expected_metrics"],
        "properties": {
          "type": { "enum": ["budget_spike", "cpc_spike", "traffic_junk", "ctr_drop", "zero_out",
                             "conv_drop", "delivery_stop", "level_shift", "gradual_drift"] },
          "duration_days": { "type": "integer", "minimum": 1, "default": 1 },
          "expected_metrics": {
            "type": "array", "minItems": 1,
            "items": { "enum": ["cost", "clicks", "impressions", "ctr", "cpc",
                                "conversions", "cvr", "cpa"] }
          }
        }
      }
    }
  },
  "if": { "properties": { "source": { "const": "synthetic" } } },
  "then": { "required": ["generator"] }
}
```

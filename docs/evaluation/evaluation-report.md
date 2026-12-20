# Anometrics — Evaluation report

| Field | Value |
| --- | --- |
| Document | `docs/evaluation/evaluation-report.md` |
| Code commit of the final runs | `ec87980` (recorded in every results row) |
| Command | `make eval` = `anometrics evaluate --manifest … --grid default` on each dataset; `make eval-variants` for the two variants of §4 |
| Raw numbers | `docs/evaluation/results/<dataset_id>/results.csv`, `results.md`, `results_by_metric.csv`; `…/variants/`; the earlier simulated variants are in `…/variants_simulated/` |
| Log | [experiment-log](experiment-log.md) |

## 1. Summary

- **Decisions made from this evidence:** CPA and CVR are evidence only: they never open an alert, raise its severity or lead its headline (D26, closes OD6). The default threshold moves from 3.0 to **3.5** (D24). A same-weekday baseline is deferred to v1.1 (D25).
- **The 70% precision target is not met.** At the new defaults precision is 36% on `synthetic_v1` and 20% to 44% on the other sets. Reasons are in §7.
- At the new defaults: false alarms are **0.77, 0.30, 0.71 and 1.07** per campaign-month (target ≤ 1: met on three of four sets). Median delay is 1 day everywhere. Major recall is 86%, 100%, 67% and 100% (target 100%: not met on two sets).
- **Known trade-off:** a drop in conversion efficiency while volumes stay normal is no longer alerted. It cost one major anomaly on `synthetic_v1` (§7).
- Two defects found on the way are fixed: a zero-conversion anomaly was retracted by the ordinary conversions pass (§5), and the real alert code now matches the simulated variant exactly (§4.3).

## 2. Datasets and method

| Dataset | Checksum (SHA-256) | Shape |
| --- | --- | --- |
| `synthetic_v1` (tuning set) | `3107b5cb74fd2938d4f036fa497b19e4abd7dc49b14657d30ea0beca1e4e0f97` | 3 accounts, 12 campaigns, 120 days, 15 anomalies of all 9 types |
| `synthetic_seasonal_v1` (hold-out) | `dbf6cfa9d6f9bcdd2f5772c9c7e1f31f112adc645ed3fcdea04e31be7a1c5cb0` | 6 campaigns, 90 days, weekend dip of 40%, 3 anomalies |
| `synthetic_small_v1` (hold-out) | `7b98383ed06adf78a42a5e51c27a96737d57dce0a8727475a32ff2057378a376` | 6 campaigns, 90 days, 5 to 30 clicks a day, 4 anomalies |
| `synthetic_shift_v1` (hold-out) | `de7525bc9e534f134b9dfa144045dbf0cf2f6f9be2fc33056ceddbb4b22449b0` | 6 campaigns, 90 days, 3 planned level shifts and 1 real spike |

For each of the 36 grid points (method {zscore, mad} × window {7, 14, 28} × threshold {2.5, 3.0, 3.5} × `zero_conv_min_baseline` {3, 5}) the dataset is replayed day by day (`as-of` from the 8th day to the day after the last) through ingest and detect, in a temporary database dropped afterwards; the main tables are never touched. Only anomalies that belong to an alert are counted as detections (a CPA or CVR anomaly with no anchor is stored but is not part of any alert, so it is not counted). A detection counts at the day it was first raised; later retracted ones are dropped. Matching follows the manifest spec §7. Two runs on the same commit give identical CSVs. Notification is not part of the replay.

## 3. Results at the new defaults (z-score, W=14, threshold 3.5, `zero_conv_min_baseline` 3, CPA/CVR as evidence)

| Dataset | Precision | Recall (all) | Recall (major) | F1 | Median delay (days) | False alarms / campaign-month | Severity agreement |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `synthetic_v1` | 36.4% | 87% | 86% | 0.512 | 1 | 0.77 | 46% |
| `synthetic_seasonal_v1` | 44.4% | 100% | 100% | 0.615 | 1 | 0.30 | 100% |
| `synthetic_small_v1` | 20.0% | 75% | 67% | 0.316 | 1 | 0.71 | 67% |
| `synthetic_shift_v1` | 35.7% | 100% | 100% | 0.526 | 1 | 1.07 | 50% |

User-marked false positives in the main database: 0 at the time of the runs (none marked in the dev database), so that figure does not inform anything yet.

### Precision by metric at the new defaults (detections / matched)

| Metric | `synthetic_v1` | `seasonal` | `small` | `shift` |
| --- | --- | --- | --- | --- |
| `cost` | 17 / 10 | 2 / 2 | 3 / 3 | 15 / 10 |
| `clicks` | 16 / 7 | 2 / 2 | 6 / 2 | 15 / 1 |
| `impressions` | 14 / 8 | 2 / 2 | 5 / 2 | 13 / 1 |
| `conversions` | 14 / 5 | 4 / 2 | none | 14 / 0 |
| `cpc` | 18 / 2 | 2 / 0 | 1 / 0 | 2 / 0 |
| `ctr` | 9 / 2 | 2 / 0 | 4 / 0 | 2 / 0 |
| `cvr` (evidence only) | 10 / 0 | 2 / 0 | none | 1 / 0 |
| `cpa` (evidence only) | 2 / 0 | none | none | 5 / 0 |

### Grid highlights (full grid under the new alert rules)

| Question | Finding |
| --- | --- |
| z-score or MAD | **z-score wins on every dataset**; MAD gives 1.5 to 31 times the false alarms at the same settings. |
| Window | 28 days gives the best F1 on three sets (W=14, threshold 3.5 on `shift`); W=14 stays the default: D24 changes only the threshold, and the gain from 28 days is small. |
| `zero_conv_min_baseline` 3 vs 5 | **No difference in any of the 72 point pairs**: no campaign in these sets has conversions between 3 and 5 a day, so these sets cannot separate the values (limitation). |

## 4. How the decisions were reached

### 4.1 Before the change (simulated variants, commit `f345e06`)

On the first run the defaults (A: threshold 3.0) gave 1.8 to 3.75 false alarms per campaign-month and precision 7% to 14%. `cpa` and `cvr` were the biggest source: on `synthetic_v1` they matched a planted anomaly 3 times in 87 detections, and 0 times in 79 on the other sets. The variants were compared with the ratio rule applied as a filter after detection:

| Variant | Dataset | Precision | False alarms / campaign-month | Major recall |
| --- | --- | --- | --- | --- |
| A (threshold 3.0) | `synthetic_v1` | 13.1% | 3.49 | 100% |
| A | `seasonal` / `small` / `shift` | 7.0% / 9.1% / 13.7% | 3.15 / 1.79 / 3.75 | 100% / 67% / 100% |
| B (threshold 3.5) | `synthetic_v1` | 23.2% | 1.60 | 100% |
| B | `seasonal` / `small` / `shift` | 12.1% / 20.0% / 23.3% | 1.73 / 0.71 / 1.96 | 100% / 67% / 100% |
| C (B + ratio as evidence) | `synthetic_v1` | 36.4% | 0.77 | 86% |
| C | `seasonal` / `small` / `shift` | 44.4% / 20.0% / 35.7% | 0.30 / 0.71 / 1.07 | 100% / 67% / 100% |

Mean of the three hold-out sets: A precision 9.9%, false alarms 2.90; B 18.5%, 1.47; **C 33.4%, 0.69**. Variant D (C plus a same-weekday baseline) was not run: the detector has no weekday baseline.

### 4.2 The threshold decision (D24)

Rule fixed in advance: if C at threshold 3.0 keeps the hold-out mean false alarms at or below 1.0 per campaign-month, keep 3.0; otherwise use 3.5. Measured with the real implementation:

| Variant | `synthetic_v1` (tuning) | `seasonal` | `small` | `shift` | Hold-out mean precision | Hold-out mean false alarms |
| --- | --- | --- | --- | --- | --- | --- |
| C at 3.0 | 17.3% / 2.30 | 19.0% / 1.01 | 9.1% / 1.79 | 17.9% / 2.74 | 15.3% | **1.85** |
| C at 3.5 | 36.4% / 0.77 | 44.4% / 0.30 | 20.0% / 0.71 | 35.7% / 1.07 | 33.4% | **0.69** |

C at 3.0 stays above 1.0 (1.85), so **the default threshold is 3.5**. Major recall on the hold-out sets is 89% for both.

### 4.3 Real implementation against the simulation

`make eval` was re-run with CPA/CVR as evidence in the real alert code. C at 3.5 reproduces the simulated C **exactly** (precision, false alarms and recall are equal on all four datasets). No difference needs explaining; the only change in method is that detections are now the anomalies that belong to an alert, which is the same set the simulation kept.

## 5. Defects found and fixed

- **A zero-conversion anomaly was retracted two days later by the ordinary conversions z-score pass** when the spread was wide (seasonal data). Reproduced by `tests/unit/detect/test_zero_conversion_retraction.py` and fixed in `detect/engine.py`. Major recall on `synthetic_seasonal_v1` went from 67% to 100%.
- `synthetic_small_v1` still misses its zero-out (L03): its campaign has about 1 conversion a day, below `zero_conv_min_baseline` (3), so the rule may not fire. That is the rule working as designed.

## 6. Targets (PRD §8.1)

| Target | Result at the new defaults | Status |
| --- | --- | --- |
| Recall, major anomalies: 100% | 86% / 100% / 67% / 100% | **Not met** (met on 2 of 4 sets) |
| Recall, all: aim ≥ 80% | 87% / 100% / 75% / 100% | Met on 3 of 4 sets |
| **Precision: aim ≥ 70% on `synthetic_v1`** | **36.4%** | **Not met** |
| False alarms ≤ 1 per campaign-month | 0.77 / 0.30 / 0.71 / 1.07 | Met on 3 of 4 sets |
| Median delay 0 to 1 day | 1 on every set | Met |

## 7. Why precision is still below 70%, and the trade-off we accepted

- **What is left is ordinary noise in the alert-opening metrics.** On `synthetic_v1` the four anchor metrics (`cost`, `clicks`, `impressions`, `conversions`) made 61 detections and 30 matched (49%); `cpc` made 18 and 2 matched, `ctr` 9 and 2 matched, and the evidence-only `cvr`/`cpa` 12 and 0. `cpc` and `ctr` still open alerts on their own. On `synthetic_shift_v1`, `clicks` and `impressions` fire on the planned level shifts, which the labels count only for the first two days (1 matched of 15 and of 13), and `conversions` matched 0 of 14.
- **Alerts count campaign-days, not metrics.** Precision is measured per alert; one noisy day with several metrics is still one false alert.
- **Small samples.** Each set has 3 to 15 anomalies, so precision and recall move a lot with one alert.
- **Known trade-off of D26:** when conversion efficiency drops but cost, clicks, impressions and conversions all stay normal (a falling conversion rate with unchanged volumes), nothing is alerted any more. This cost the planted checkout problem A06 on `synthetic_v1` (major recall 86% instead of 100%): it was seen only through `cvr` and `cpa`. A drop in the conversions count itself, or a zero, is still alerted.
- **Candidate v1.1 fix:** count-aware tests for ratio metrics (for example a binomial test of conversions out of clicks and a rate test on cost per conversion), so a real efficiency drop can open an alert without the count noise that made CPA and CVR the largest false-alarm source.
- Other open items: `cpc`/`ctr` noise, and the gradual drift A09, which no variant detects.

## 8. Locked test changes (D24)

Reason for all of them: "D24: default threshold changed by evaluation evidence". Only the threshold value on the named lines changed.

| File | Line | Change |
| --- | --- | --- |
| `tests/acceptance/test_pr04_schema.py` | 104 | database default threshold `3.0` → `3.5` |
| `tests/acceptance/test_pr09_rules.py` | 154 | default-settings anomaly threshold `3.0` → `3.5` |
| `tests/acceptance/test_pr19_settings.py` | 11 | default settings payload threshold `3.0` → `3.5` |
| `tests/acceptance/test_pr19_settings.py` | 72 | the value set in the history test `3.5` → `3.0`, so it is still a change from the new default |
| `tests/acceptance/test_pr25_evaluation.py` | 92 | quick-grid row threshold `3.0` → `3.5` |
| `frontend/e2e/tests/settings.spec.ts` | 15 and 22 | the threshold the E2E-06 test saves and expects, `3.5` → `3.2` (D24 made 3.5 the default, so saving 3.5 is no longer a change and writes no history row; 3.2 keeps the intent: a non-default decimal threshold is saved, shown unchanged and audited) |
| `frontend/e2e/tests/scope-links.spec.ts` | 17-27 and 70-76 | not an expectation change: the other user's alert, account and campaign are now looked up through the API as the account's owner and chosen as ones the viewer (meera) cannot see (new helper `foreignTargets` in `e2e/support/api.ts`), instead of taking `items[0]` of arjun's lists. Every assertion is unchanged. Reason: an intermittent failure of this spec in a full run; the test relied on list order and shared demo data |

## 9. Readability review (AN-107)

**Not done.** It needs a non-technical person to read 10 sampled alerts and state what changed and what to check (PRD §8.2, target at least 9 of 10). It is on the manual checks list before merge; record the result here. The alert text itself changed only in that CPA and CVR now appear as supporting lines.

## 10. Limitations

- All results are on **synthetic data** made by the generator the detector was developed against (risk R14). Real accounts will differ; the numbers are a regression baseline, not a promise. No public dataset (OD5) was evaluated.
- Variant C and the threshold were chosen with `synthetic_v1` as the tuning set, but all four sets' per-metric tables were visible when C was designed.
- Each set has 3 to 15 planted anomalies; recall moves in steps of 7 to 33 points.
- `zero_conv_min_baseline` cannot be tuned with these sets.
- False alarms are counted against the labels only: an alert on something real but unlabelled counts as false.
- The replay uses ingest and detect only (no notification, no weekly retention) and starts scoring on day 8; campaign-months are `campaigns × days replayed ÷ 30`.
- The real-user false-positive count was 0.

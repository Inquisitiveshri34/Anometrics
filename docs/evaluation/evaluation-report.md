# Anometrics — Evaluation report

| Field | Value |
| --- | --- |
| Document | `docs/evaluation/evaluation-report.md` |
| Code commit of the runs | `71c1e4a` (every `results.csv` row records it) |
| Command | `make eval` = `anometrics evaluate --manifest … --grid default` on each dataset |
| Raw numbers | `docs/evaluation/results/<dataset_id>/results.csv`, `results.md`, `results_by_metric.csv` |
| Log | [experiment-log](experiment-log.md) |

## 1. Summary

- At the **current defaults** (z-score, 14 days, threshold 3.0, `zero_conv_min_baseline` 3) detection is **fast and finds the big problems on most sets, but it raises far too many false alarms**. Median delay is 1 day on every set. False alarms are 1.8 to 3.7 per campaign-month, against the target of at most 1. Precision is 3% to 14%, against the aim of at least 70% on `synthetic_v1`. **Both targets are not met.**
- Recall of major anomalies is 100% on `synthetic_v1` and `synthetic_shift_v1`, but **67% on `synthetic_seasonal_v1` and `synthetic_small_v1`**: in both, the `zero_out` anomaly is missed (§5).
- The false alarms come almost entirely from the ratio and conversion metrics (`cpa`, `cvr`, `conversions`, `ctr`, `cpc`), not from the volume metrics (§4).
- **No default was changed in this PR.** The evidence points at threshold 3.5 (§6); that needs your decision, because the locked PR-25 test pins the quick grid to threshold 3.0 and changing it needs a defaults migration.

## 2. Datasets and method

| Dataset | Checksum (SHA-256) | Shape |
| --- | --- | --- |
| `synthetic_v1` | `3107b5cb74fd2938d4f036fa497b19e4abd7dc49b14657d30ea0beca1e4e0f97` | 3 accounts, 12 campaigns, 120 days, 15 anomalies of all 9 types |
| `synthetic_seasonal_v1` | `dbf6cfa9d6f9bcdd2f5772c9c7e1f31f112adc645ed3fcdea04e31be7a1c5cb0` | 6 campaigns, 90 days, weekend dip of 40%, 3 anomalies |
| `synthetic_small_v1` | `7b98383ed06adf78a42a5e51c27a96737d57dce0a8727475a32ff2057378a376` | 6 campaigns, 90 days, 5 to 30 clicks a day, 4 anomalies |
| `synthetic_shift_v1` | `de7525bc9e534f134b9dfa144045dbf0cf2f6f9be2fc33056ceddbb4b22449b0` | 6 campaigns, 90 days, 3 planned level shifts and 1 real spike |

Method: for each of the 36 grid points (method {zscore, mad} × window {7, 14, 28} × threshold {2.5, 3.0, 3.5} × `zero_conv_min_baseline` {3, 5}) the dataset is replayed day by day (`as-of` from the 8th day to the day after the last) through ingest and detect, in a temporary database that is dropped afterwards. The main tables are never touched. Detections are matched to labels with the rules of the manifest spec §7 and the brief (a detection counts at the day it was first raised; detections later retracted are dropped). Notification is not part of the replay. The runs are reproducible: two runs on the same commit give identical CSVs.

## 3. Results at the current defaults

| Dataset | Precision | Recall (all) | Recall (major) | F1 | Median delay (days) | False alarms / campaign-month | Severity agreement |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `synthetic_v1` | 13.1% | 100% | 100% | 0.232 | 1 | 3.49 | 53% |
| `synthetic_seasonal_v1` | 3.5% | 67% | 67% | 0.067 | 1 | 3.27 | 100% |
| `synthetic_small_v1` | 9.1% | 75% | 67% | 0.162 | 1 | 1.79 | 67% |
| `synthetic_shift_v1` | 13.7% | 100% | 100% | 0.241 | 1 | 3.75 | 50% |

User-marked false positives in the main database: 0 at the time of the runs (the demo database had none marked), so that figure says nothing yet.

### Grid highlights

| Question | Finding |
| --- | --- |
| z-score or MAD | **z-score wins on every dataset.** MAD at the same settings gives 1.5 to 3 times the false alarms and lower precision, and loses major recall at W=14, threshold 3.0 on `synthetic_v1`. |
| Window | 28 days is slightly better than 14, which is better than 7, for precision; 28 days at threshold 3.5 loses a major anomaly on `synthetic_v1`. |
| Threshold | Raising it from 3.0 to 3.5 roughly halves false alarms and costs at most one anomaly. |
| `zero_conv_min_baseline` 3 vs 5 | **No difference in any of the 72 point pairs.** None of the sets has a campaign whose conversions sit between 3 and 5 a day, so these datasets cannot separate the two values (limitation). |

## 4. Precision and severity agreement by metric (OD6)

Defaults (z-score, 14, 3.0, 3), counted per detection (one metric on one day). "TP" = matched a planted anomaly.

| Metric | `synthetic_v1` detections / TP | `seasonal` | `small` | `shift` | Severity agrees (matched, all sets) |
| --- | --- | --- | --- | --- | --- |
| `cost` | 34 / 10 | 2 / 2 | 10 / 3 | 18 / 10 | 70%, 100%, 67%, 70% |
| `clicks` | 40 / 7 | 2 / 2 | 14 / 2 | 17 / 1 | 71%, 100%, 100%, 100% |
| `impressions` | 19 / 8 | 2 / 2 | 10 / 2 | 16 / 1 | 63%, 100%, 100%, 100% |
| `conversions` | 41 / 5 | 7 / 0 | none | 31 / 0 | 100% (5 checked) |
| **`cpa`** | **58 / 2** | **33 / 0** | none | **27 / 0** | 50% (2 checked) |
| **`cvr`** | **29 / 1** | **15 / 0** | none | **4 / 0** | 100% (1 checked) |
| `cpc` | 40 / 4 | 6 / 0 | 4 / 0 | 8 / 0 | 50% |
| `ctr` | 17 / 2 | 6 / 0 | 11 / 0 | 4 / 0 | 0% |

**Reading for OD6.** `cpa` and `cvr` together are 87 of 278 detections on `synthetic_v1` and only 3 of them match a planted anomaly (3.4%); on the other three sets they matched none out of 79. They are the largest single source of false alarms, and the few matches are too few to say anything about severity agreement. The same is true of `conversions`, `cpc` and `ctr` to a lesser degree. The volume metrics (`cost`, `clicks`, `impressions`) are the ones that find real problems. This supports option (a) of OD6 (cap `cpa`/`cvr` severity at `warning`) as the minimum, and says option (c) alone is not enough because `conversions` itself is noisy. It was not applied here: severity rules belong to the detection code, which this PR does not touch (decision D24).

## 5. Findings that need a decision or a fix

1. **Seasonal data hides a real tracking failure.** On `synthetic_seasonal_v1` (anomaly Z02) and `synthetic_small_v1` (anomaly L03) the `zero_out` anomaly is raised by the zero-conversion rule the next morning and then **retracted** two days later, because the ordinary conversions z-score for the same day (scored after the 2-day lag) is below the threshold. Weekend swings make the spread wide, so zero conversions look "not unusual" to the z-score, and the retraction logic in `anometrics/detect/engine.py` removes the stronger zero-conversion finding. A zero-conversion anomaly should not be retracted by the z-score pass. This is a defect in PR-09/10 logic, found by this evaluation, and is **not fixed here** (out of scope); it explains the 67% major recall on those two sets.
2. **False alarms exceed the target everywhere** at default settings (§3).
3. **Same-weekday baseline** (open question in detection-method §12). On `synthetic_seasonal_v1` the false alarms (3.27 per campaign-month at defaults) are the same size as on the non-seasonal `synthetic_v1`, and the seasonal set's volume metrics produced no false alarms at all (`cost`, `clicks`, `impressions`: 6 detections, 6 matches). The weekend effect shows up in the ratio metrics instead. The evidence does not show a same-weekday baseline to be the first thing to fix; fix findings 1 and the ratio-metric noise first and measure again (decision D25).

## 6. Chosen defaults

| Setting | Current | Evidence says | Done in this PR |
| --- | --- | --- | --- |
| method | zscore | zscore (better on 4 of 4 sets) | kept |
| window | 14 | 14 or 28 | kept |
| threshold | 3.0 | **3.5** (v1: precision 23%, recall 93%, major recall 100%, false alarms 1.6; small: 0.7; seasonal: 1.85; shift: 1.96) | **kept at 3.0, recommendation only** |
| `zero_conv_min_baseline` | 3 | no difference | kept |

Even threshold 3.5 does not reach the false-alarm target of 1 on three of the four sets, nor 70% precision on `synthetic_v1` (23%). Reaching them needs the ratio-metric work in §4 and finding 1, not only a threshold. The table above is the full evidence; the recommendation is for you to accept or reject. If accepted, a follow-up PR changes the default, adds the defaults migration `20270310_0007_detection_defaults.py` and updates the quick grid and its locked test.

## 7. Targets (PRD §8.1)

| Target | Result | Status |
| --- | --- | --- |
| Recall, major anomalies: 100% | 100% on 2 of 4 sets; 67% on seasonal and small | **Not met** |
| Recall, all: aim ≥ 80% | 100% / 67% / 75% / 100% | Met on 2 of 4 sets |
| Precision: aim ≥ 70% on `synthetic_v1` | 13.1% | **Not met** |
| False alarms ≤ 1 per campaign-month | 1.79 to 3.75 | **Not met** |
| Median delay 0 to 1 day | 1 on every set | Met |

## 8. Readability review (AN-107)

**Not done.** It needs a non-technical person to read 10 sampled alerts and state what changed and what to check (PRD §8.2, target at least 9 of 10). It is on the manual checks list before merge; record the result here.

## 9. Limitations

- All results are on **synthetic data** made by the same generator that the detector was developed against (risk R14). Real accounts will differ; the numbers are a regression baseline, not a promise. No public dataset (OD5) was evaluated.
- Each stress set has 3 or 4 planted anomalies. A single missed anomaly moves recall by 25 to 33 points; read recall as indicative only.
- `zero_conv_min_baseline` cannot be tuned with these sets (§3).
- False alarms are counted against the labels only. An alert on something real but unlabelled counts as false.
- The user-marked false-positive count comes from the main database and was 0, so it does not yet inform anything.
- The replay uses ingest and detect only (no notification, no weekly retention step), and starts scoring on day 8.
- Campaign-months are `campaigns × days replayed ÷ 30`.

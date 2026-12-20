# Anometrics — Evaluation report

| Field | Value |
| --- | --- |
| Document | `docs/evaluation/evaluation-report.md` |
| Code commit of the runs | `f345e06` (every results row records it; includes the zero-conversion fix, §5) |
| Command | `make eval` = `anometrics evaluate --manifest … --grid default` on each dataset |
| Raw numbers | `docs/evaluation/results/<dataset_id>/results.csv`, `results.md`, `results_by_metric.csv` |
| Log | [experiment-log](experiment-log.md) |

## 1. Summary

- At the **current defaults** (variant A: z-score, 14 days, threshold 3.0, `zero_conv_min_baseline` 3) detection is **fast and finds the big problems, but raises far too many false alarms**. Median delay is 1 day on every set. False alarms are 1.8 to 3.7 per campaign-month, against the target of at most 1. Precision is 7% to 14%, against the aim of at least 70% on `synthetic_v1`. **Both targets are not met.**
- The zero-conversion retraction defect found in the first run is **fixed** (§5). Major recall at the defaults is now 100% on three sets and 67% on `synthetic_small_v1`, where the zero-out is missed by design of the rule (baseline below `zero_conv_min_baseline`).
- False alarms come almost entirely from `cpa`, `cvr` and `conversions`, `ctr`, `cpc`, not from the volume metrics (§4).
- Variants B (threshold 3.5) and C (B plus ratio metrics as evidence only) were compared in §10. **C is best on the three hold-out sets** but costs one major anomaly on the tuning set, and still does not reach precision 70%.
- **No default was changed.** Changing the default threshold conflicts with locked tests (§10.3).

## 2. Datasets and method

| Dataset | Checksum (SHA-256) | Shape |
| --- | --- | --- |
| `synthetic_v1` | `3107b5cb74fd2938d4f036fa497b19e4abd7dc49b14657d30ea0beca1e4e0f97` | 3 accounts, 12 campaigns, 120 days, 15 anomalies of all 9 types |
| `synthetic_seasonal_v1` | `dbf6cfa9d6f9bcdd2f5772c9c7e1f31f112adc645ed3fcdea04e31be7a1c5cb0` | 6 campaigns, 90 days, weekend dip of 40%, 3 anomalies |
| `synthetic_small_v1` | `7b98383ed06adf78a42a5e51c27a96737d57dce0a8727475a32ff2057378a376` | 6 campaigns, 90 days, 5 to 30 clicks a day, 4 anomalies |
| `synthetic_shift_v1` | `de7525bc9e534f134b9dfa144045dbf0cf2f6f9be2fc33056ceddbb4b22449b0` | 6 campaigns, 90 days, 3 planned level shifts and 1 real spike |

Method: for each of the 36 grid points (method {zscore, mad} × window {7, 14, 28} × threshold {2.5, 3.0, 3.5} × `zero_conv_min_baseline` {3, 5}) the dataset is replayed day by day (`as-of` from the 8th day to the day after the last) through ingest and detect, in a temporary database that is dropped afterwards. The main tables are never touched. Detections are matched to labels with the rules of the manifest spec §7 and the brief (a detection counts at the day it was first raised; detections later retracted are dropped). Notification is not part of the replay. The runs are reproducible: two runs on the same commit give identical CSVs.

## 3. Results at the current defaults (variant A, after the zero-conversion fix)

| Dataset | Precision | Recall (all) | Recall (major) | F1 | Median delay (days) | False alarms / campaign-month | Severity agreement |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `synthetic_v1` | 13.1% | 100% | 100% | 0.232 | 1 | 3.49 | 53% |
| `synthetic_seasonal_v1` | 7.0% | 100% | 100% | 0.131 | 1 | 3.15 | 100% |
| `synthetic_small_v1` | 9.1% | 75% | 67% | 0.162 | 1 | 1.79 | 67% |
| `synthetic_shift_v1` | 13.7% | 100% | 100% | 0.241 | 1 | 3.75 | 50% |

User-marked false positives in the main database: 0 at the time of the runs (none marked in the dev database), so that figure says nothing yet.

### Grid highlights

| Question | Finding |
| --- | --- |
| z-score or MAD | **z-score wins on every dataset.** MAD at the same settings gives 1.3 to 4.8 times the false alarms. Best F1 on each set is z-score (W=28, threshold 3.5 on three sets; W=14, 3.5 on `shift`). |
| Window | 28 days is slightly better than 14, which is better than 7, for precision; 28 days at threshold 3.5 loses a major anomaly on `synthetic_v1` in the first run. |
| Threshold | Raising it from 3.0 to 3.5 roughly halves false alarms and costs at most one anomaly. |
| `zero_conv_min_baseline` 3 vs 5 | **No difference in any of the 72 point pairs.** None of the sets has a campaign whose conversions sit between 3 and 5 a day, so these datasets cannot separate the two values (limitation). |

## 4. Precision and severity agreement by metric (OD6)

Defaults (z-score, 14, 3.0, 3), counted per detection (one metric on one day). "TP" = matched a planted anomaly.

| Metric | `synthetic_v1` detections / TP | `seasonal` | `small` | `shift` | Severity agrees (matched, all sets) |
| --- | --- | --- | --- | --- | --- |
| `cost` | 34 / 10 | 2 / 2 | 10 / 3 | 18 / 10 | 70%, 100%, 67%, 70% |
| `clicks` | 40 / 7 | 2 / 2 | 14 / 2 | 17 / 1 | 71%, 100%, 100%, 100% |
| `impressions` | 19 / 8 | 2 / 2 | 10 / 2 | 16 / 1 | 63%, 100%, 100%, 100% |
| `conversions` | 41 / 5 | 9 / 2 | none | 31 / 0 | 100% (5 checked) |
| **`cpa`** | **58 / 2** | **33 / 0** | none | **27 / 0** | 50% (2 checked) |
| **`cvr`** | **29 / 1** | **15 / 0** | none | **4 / 0** | 100% (1 checked) |
| `cpc` | 40 / 4 | 6 / 0 | 4 / 0 | 8 / 0 | 50% |
| `ctr` | 17 / 2 | 6 / 0 | 11 / 0 | 4 / 0 | 0% |

**Reading for OD6.** `cpa` and `cvr` together are 87 of 278 detections on `synthetic_v1` and only 3 of them match a planted anomaly (3.4%); on the other three sets they matched none out of 79. They are the largest single source of false alarms, and the few matches are too few to say anything about severity agreement. The same is true of `conversions`, `cpc` and `ctr` to a lesser degree. The volume metrics (`cost`, `clicks`, `impressions`) are the ones that find real problems. This supports option (a) of OD6 (cap `cpa`/`cvr` severity at `warning`) as the minimum, and says option (c) alone is not enough because `conversions` itself is noisy. It was not applied here: severity rules belong to the detection code, which this PR does not touch (decision D24).

## 5. Findings

1. **Fixed: seasonal data hid a real tracking failure.** The zero-conversion rule raised the anomaly the next morning, and two days later the ordinary conversions z-score pass for the same day retracted it, because weekend swings widen the spread so that a zero scored below the threshold. A test reproduces it (`tests/unit/detect/test_zero_conversion_retraction.py`) and `detect/engine.py` no longer retracts a conversions flag while the zero-conversion rule still holds. Effect: major recall on `synthetic_seasonal_v1` went from 67% to 100% and its false alarms from 3.27 to 3.15.
2. **Still open: `synthetic_small_v1` misses its zero-out (L03).** Campaign L-04 averages about 1 conversion a day, below `zero_conv_min_baseline` (3), so the rule is not allowed to fire. That is the rule working as designed; the dataset shows the trade-off of that minimum rather than a bug. Lowering it would raise false zero alerts and these sets cannot measure that (§3).
3. **False alarms exceed the target everywhere** at default settings (§3).
4. **Same-weekday baseline** (D25). The seasonal set's volume metrics raised no false alarms at the defaults (`cost`, `clicks`, `impressions`: 6 detections, 6 matches); the weekend effect shows up in the ratio metrics. The detector has no same-weekday baseline, so it cannot be evaluated here (variant D, §10).

## 6. Chosen defaults

| Setting | Current | Evidence says | Done in this PR |
| --- | --- | --- | --- |
| method | zscore | zscore (better on 4 of 4 sets) | kept |
| window | 14 | 14 or 28 | kept |
| threshold | 3.0 | 3.5 (§10) | **kept at 3.0** |
| `zero_conv_min_baseline` | 3 | no difference | kept |

Threshold 3.5 alone does not reach the targets (§10). Any change of the default needs a follow-up PR (§10.3).

## 7. Targets (PRD §8.1)

| Target | Result at the defaults (A) | Status |
| --- | --- | --- |
| Recall, major anomalies: 100% | 100% / 100% / 67% / 100% | **Not met** (met on 3 of 4 sets) |
| Recall, all: aim ≥ 80% | 100% / 100% / 75% / 100% | Met on 3 of 4 sets |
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

## 10. Variants A to D and the choice of defaults

### 10.1 What was compared

| Variant | Definition |
| --- | --- |
| A | Current defaults (z-score, W=14, threshold 3.0) |
| B | A with threshold 3.5 |
| C | B, and `cpa` / `cvr` never open an alert on their own: they are kept as evidence only when `cost`, `clicks`, `impressions` or `conversions` of the same campaign and day is also anomalous |
| D | C plus a same-weekday baseline: **not supported** by the detector (its baseline has no weekday logic) or by the grid, so it was not run |

C is **simulated in the evaluation**: the replay runs the unchanged detector and then drops ratio detections that have no anchor metric on the same campaign-day. No production alert code was changed. Commit `f345e06`; files `docs/evaluation/results/<dataset>/variants/`. `synthetic_v1` is the tuning set; the other three are hold-out.

### 10.2 Results

| Variant | Dataset | Precision | False alarms / campaign-month | Major recall | Median delay |
| --- | --- | --- | --- | --- | --- |
| A | `synthetic_v1` (tuning) | 13.1% | 3.49 | 100% | 1 |
| A | `synthetic_seasonal_v1` | 7.0% | 3.15 | 100% | 1 |
| A | `synthetic_small_v1` | 9.1% | 1.79 | 67% | 1 |
| A | `synthetic_shift_v1` | 13.7% | 3.75 | 100% | 1 |
| B | `synthetic_v1` (tuning) | 23.2% | 1.60 | 100% | 1 |
| B | `synthetic_seasonal_v1` | 12.1% | 1.73 | 100% | 1 |
| B | `synthetic_small_v1` | 20.0% | 0.71 | 67% | 1 |
| B | `synthetic_shift_v1` | 23.3% | 1.96 | 100% | 1 |
| C | `synthetic_v1` (tuning) | 36.4% | 0.77 | **86%** | 1 |
| C | `synthetic_seasonal_v1` | 44.4% | 0.30 | 100% | 1 |
| C | `synthetic_small_v1` | 20.0% | 0.71 | 67% | 1 |
| C | `synthetic_shift_v1` | 35.7% | 1.07 | 100% | 1 |

Mean over the three hold-out sets: A precision 9.9%, false alarms 2.90; B 18.5%, 1.47; **C 33.4%, 0.69**. Major recall on hold-out is 89% for all three variants (the same `small` miss).

Precision per metric (detections / matched, precision), by variant on each dataset:

| Metric | A v1 | A seasonal | A small | A shift | B v1 | B seasonal | B small | B shift | C v1 | C seasonal | C small | C shift |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `cost` | 34/10 (29%) | 2/2 (100%) | 10/3 (30%) | 18/10 (56%) | 17/10 (59%) | 2/2 (100%) | 3/3 (100%) | 15/10 (67%) | same as B | | | |
| `clicks` | 40/7 (18%) | 2/2 (100%) | 14/2 (14%) | 17/1 (6%) | 16/7 (44%) | 2/2 (100%) | 6/2 (33%) | 15/1 (7%) | same as B | | | |
| `impressions` | 19/8 (42%) | 2/2 (100%) | 10/2 (20%) | 16/1 (6%) | 14/8 (57%) | 2/2 (100%) | 5/2 (40%) | 13/1 (8%) | same as B | | | |
| `conversions` | 41/5 (12%) | 9/2 (22%) | none | 31/0 (0%) | 14/5 (36%) | 4/2 (50%) | none | 14/0 (0%) | same as B | | | |
| `cpa` | 58/2 (3%) | 33/0 (0%) | none | 27/0 (0%) | 36/2 (6%) | 21/0 (0%) | none | 19/0 (0%) | 2/0 (0%) | none | none | 5/0 (0%) |
| `cvr` | 29/1 (3%) | 15/0 (0%) | none | 4/0 (0%) | 17/0 (0%) | 7/0 (0%) | none | 2/0 (0%) | 10/0 (0%) | 2/0 (0%) | none | 1/0 (0%) |
| `cpc` | 40/4 (10%) | 6/0 (0%) | 4/0 (0%) | 8/0 (0%) | 18/2 (11%) | 2/0 (0%) | 1/0 (0%) | 2/0 (0%) | same as B | | | |
| `ctr` | 17/2 (12%) | 6/0 (0%) | 11/0 (0%) | 4/0 (0%) | 9/2 (22%) | 2/0 (0%) | 4/0 (0%) | 2/0 (0%) | same as B | | | |

`cpa` and `cvr` matched a planted anomaly only 3 times in 87 detections at A on `synthetic_v1` and 0 times in 79 on the others; as evidence behind an anchor (C) the few that remain are also unmatched, so they add no precision, only explanation. `cpc` and `ctr` are the next noisiest (0 matches in 18 and 21 hold-out detections at A).

### 10.3 Reading

- **Best on hold-out: C**, on both precision (33% vs 18% for B and 10% for A) and false alarms (0.69 vs 1.47 and 2.90), with the same recall as A and B. It is also best on the tuning set on precision and false alarms. It is the only variant under 1 false alarm per campaign-month on two hold-out sets (`seasonal` 0.30, `small` 0.71); `shift` is 1.07.
- **Cost of C:** on `synthetic_v1` it misses the conv_drop A06 (major recall 86%, recall 87%): that anomaly is flagged only through `cvr` and `cpa`, not through `conversions`, so it is dropped. C also still misses the gradual drift A09 (same in B).
- **No variant reaches precision 70%** (best 36% on `synthetic_v1`). The remaining noise is `cpc`, `ctr`, `clicks` on `shift` (planned level shifts) and `conversions`.
- **Caution:** the hold-out sets have 3 to 4 anomalies each, so recall moves in steps of 25 to 33 points, and variant C was designed after the per-metric tables of all four sets were in view. Treat the hold-out ranking as strong evidence for dropping standalone ratio alerts, not as a final number.

### 10.4 Does a default change conflict with locked tests?

Changing the default threshold from 3.0 to 3.5 would break these locked tests, which pin 3.0 as the default:

- `tests/acceptance/test_pr25_evaluation.py`: the quick-grid row must have threshold 3.0 (and `recall_major == 1.0` must still hold on `synthetic_mini`).
- `tests/acceptance/test_pr09_rules.py`: a default-settings anomaly must report `threshold == 3.0`.
- `tests/acceptance/test_pr04_schema.py`: the `detection_settings.threshold` column default must be 3.0.
- `tests/acceptance/test_pr19_settings.py` uses 3.0 in its default settings payload; it needs checking against the settings defaults.

Changing it therefore means: a defaults migration (`20270310_0007_detection_defaults.py`), and the owner's decision to amend these tests. Variant C is a bigger change (alert grouping and severity rules, PR-09/10 behaviour). Neither was done.

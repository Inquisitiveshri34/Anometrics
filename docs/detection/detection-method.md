# Anometrics — Detection Method

> Exactly how Anometrics decides that a campaign's day is unusual: which metrics are checked and when, how the baseline window is chosen, the z-score and robust (MAD) formulas, the spread floor, minimum-volume and minimum-history rules, the zero-conversion rule, how severity is assigned, how revised data retracts anomalies, worked examples with real arithmetic, the expected false-alarm rate, known limitations and how the method will be evaluated.

| Field | Value |
| --- | --- |
| Document | `docs/detection/detection-method.md` |
| Version | 0.1 (draft) |
| Author | Diya Shrivastava |
| Last updated | 2026-12-17 |
| Code | `backend/anometrics/detect/` (pure functions, no I/O): [`types.py`](../../backend/anometrics/detect/types.py), [`metrics.py`](../../backend/anometrics/detect/metrics.py), [`baseline.py`](../../backend/anometrics/detect/baseline.py), [`scoring.py`](../../backend/anometrics/detect/scoring.py), [`rules.py`](../../backend/anometrics/detect/rules.py), [`severity.py`](../../backend/anometrics/detect/severity.py), [`zero_conversion.py`](../../backend/anometrics/detect/zero_conversion.py), [`engine.py`](../../backend/anometrics/detect/engine.py) |
| Related | [functional-requirements FR-07 – FR-09, FR-18](../requirements/functional-requirements.md#e3--detection) · [alert-message-spec](alert-message-spec.md) · [dataset-manifest-spec](../data/dataset-manifest-spec.md) · [decision-log D1–D5, D13, D15](../planning/decision-log.md) |

---

## 1. The idea in one paragraph

For each campaign and each metric, Anometrics looks at the **recent normal**: the last 14 clean days. It measures the **centre** of those days (mean, or median for the robust method) and how much they usually **vary** (standard deviation, or MAD). It then asks how many "usual variations" away today is. That number is the **z-score**. If it is 3 or more, and there is enough data for the comparison to mean something, the day is flagged. The alert reports the result in everyday terms ("3.2× the 14-day average"), and keeps the statistics for anyone who wants to check.

---

## 2. Concepts first

### 2.1 Why compare a campaign with itself
₹5,000 a day is normal for a large campaign and a disaster for a small one. A fixed rule ("alert above ₹5,000") must be chosen per campaign and breaks when budgets change. Comparing each campaign with **its own recent history** adapts automatically.

### 2.2 Mean and standard deviation
- **Mean (μ)**: the average of the baseline days.
- **Standard deviation (σ)**: the typical distance of a day from the mean. Sample formula: σ = √(Σ(xᵢ − μ)² ÷ (n − 1)).
- **z-score**: z = (x − μ) ÷ σ. If daily values were roughly bell-shaped, |z| ≥ 3 would happen by chance on about **0.27%** of days.

### 2.3 Why a robust option (median and MAD)
The mean and standard deviation are pulled by extreme values. One unflagged spike in the baseline inflates σ so much that the next spike looks normal (worked example 2 shows this). The **median** and the **median absolute deviation (MAD)** ignore a few extreme values:
- MAD = median(|xᵢ − median(x)|)
- Robust z: z_r = (x − median) ÷ (1.4826 × MAD). The constant 1.4826 (= 1 ÷ 0.6745) makes the robust z comparable to the normal z when data is bell-shaped.

### 2.4 Why exclude flagged days
If yesterday's spike stays in the baseline, it raises tomorrow's "normal" and can hide a repeat. So days already flagged on a metric are left out of that metric's baseline (with a cap, §4.3, so a permanent change eventually becomes the new normal).

### 2.5 Why a spread floor
If a campaign spent exactly ₹1,000 every day for 14 days, σ = 0 and any change gives an infinite z-score. A **floor** on the spread (5% of the baseline, or a small absolute minimum) keeps z-scores meaningful for very stable series.

---

## 3. Inputs and outputs

### 3.1 Inputs to `score_campaign`

| Input | Description |
| --- | --- |
| `series` | Daily rows for one campaign: date, impressions, clicks, cost, conversions, ctr, cpc, cvr, cpa, `is_filled` — from `v_campaign_daily` for `[target − 2W, target]` |
| `flagged` | Set of `(metric, date)` with active anomalies before the target date |
| `targets` | Dates to score per metric group (§3.3), plus any **dirty dates** from re-ingest |
| `settings` | Method, W, threshold, min history, min volume, zero-conversion parameters, conversion lag |
| `campaign_info` | First active date, status and status change date |

### 3.2 Metrics

| Metric | Definition | Type |
| --- | --- | --- |
| `cost` | Σ cost for the day (currency units) | Volume |
| `clicks` | Count | Volume |
| `impressions` | Count | Volume |
| `ctr` | clicks ÷ impressions | Ratio |
| `cpc` | cost ÷ clicks | Ratio |
| `conversions` | Count (may be fractional) | Conversion |
| `cvr` | conversions ÷ clicks | Conversion ratio |
| `cpa` | cost ÷ conversions | Conversion ratio |

Ratios are computed per day from that day's counts (never stored, DF-1). A ratio that is undefined on a day (division by zero) is **missing** for that day: it is neither scored nor used in baselines.

### 3.3 Which dates are scored

| Metric group | Target date | Why |
| --- | --- | --- |
| Volume (`cost`, `clicks`, `impressions`) and `ctr`, `cpc` | `today_local − 1` | Final within hours; fastest detection |
| Zero-conversion rule | `today_local − 1` | Tracking failures must be caught next morning |
| Conversion (`conversions`, `cvr`, `cpa`) general rule | `today_local − 1 − conversion_lag_days` (default lag 2 → `today − 3`) | Late-attributed conversions are still arriving for recent days; scoring them early would create false drops |
| Any metric | Every **dirty date** in the lookback range (a value was revised) | So corrections can add or retract anomalies |

Targets are deduplicated and sorted by date, then by metric order. A dirty date on or after the run date is ignored. A dirty date gets the volume metrics always, and the conversion metrics only when it is at least `conversion_lag_days + 1` days old, so a revision never scores immature conversion data.

### 3.4 Output

```text
ScoreResult
  anomalies:   list[Anomaly]      # new or updated, with all fields in FR-09
  retractions: list[(metric, date)]  # previously active anomalies that no longer qualify
  skips:       list[(metric, date, reason)]  # LOW_VOLUME, INSUFFICIENT_HISTORY, UNDEFINED, INACTIVE
```

---

## 4. Baseline selection

### 4.1 Algorithm

Implemented by `select_baseline` in [`baseline.py`](../../backend/anometrics/detect/baseline.py); metric values (§3.2) by `value` in [`metrics.py`](../../backend/anometrics/detect/metrics.py).

```text
function select_baseline(series, metric, target_date, flagged, W, min_history, max_excluded):
    candidates = days d in series with target_date − 2W ≤ d < target_date, newest first
    candidates = [d for d in candidates
                  if d ≥ campaign.first_active_date
                  and campaign was ENABLED on d
                  and value(metric, d) is defined]          # ratios may be undefined
    excluded = 0
    window = []
    for d in candidates:
        if (metric, d) in flagged and excluded < max_excluded:
            excluded += 1
            continue                                        # skip a known anomaly
        window.append(d)
        if len(window) == W: break
    if len(window) < min_history:
        return SKIP(INSUFFICIENT_HISTORY)
    return window                                           # up to W clean days
```

Defaults: `W = 14`, `min_history = 7`, `max_excluded = 3`.

### 4.2 Filled days
Gap-filled zero days (FR-17) **are** included: they are real zeros (the campaign was enabled and the source confirmed no activity). Days before `first_active_date` and days while the campaign was paused are **not** included.

### 4.3 The exclusion cap (persistent changes)
If a campaign's spend genuinely doubles and stays there (a planned budget increase), excluding every flagged day would keep the old normal forever and alert every day. With `max_excluded = 3`, at most three flagged days are skipped; older flagged days are re-admitted, so the baseline moves towards the new level and alerts fade out over the following days. The alert text says when a change has continued for several days ([alert-message-spec §6](alert-message-spec.md#6-special-cases)). Users can also **mute** the campaign during planned changes (FR-21).

---

## 5. Scoring

### 5.1 Formulas

Implemented by `centre_and_spread`, `spread_floor` and `score_value` in [`scoring.py`](../../backend/anometrics/detect/scoring.py); constants and defaults live in [`types.py`](../../backend/anometrics/detect/types.py).

For the chosen window values x₁…xₙ and the target value x:

| Quantity | `zscore` method | `mad` method |
| --- | --- | --- |
| Centre `b` | μ = mean(xᵢ) | m = median(xᵢ) |
| Spread `s` | σ = sample standard deviation | 1.4826 × MAD |
| Floor `f` | max(0.05 × \|b\|, abs_floor[metric]) | same |
| Effective spread | s_eff = max(s, f) | same |
| Score | z = (x − b) ÷ s_eff | same |
| Ratio | r = x ÷ b (null if b = 0) | same |
| Direction | `spike` if x > b, `drop` if x < b | same |

### 5.2 Absolute floors

| Metric | abs_floor | Reason |
| --- | --- | --- |
| cost | 1 currency unit | Avoids infinite z on flat tiny spend |
| clicks | 1 | |
| impressions | 10 | |
| conversions | 0.5 | Conversions are small, lumpy counts |
| ctr | 0.001 (0.1 percentage points) | |
| cvr | 0.002 | |
| cpc | 0.05 × baseline (relative floor dominates) | |
| cpa | 0.05 × baseline | |

**Zero effective spread is "missing".** `cpc` and `cpa` have no absolute floor, so when the baseline is 0 the effective spread is 0 and z would be infinite. A z-score is stored `NOT NULL` and returned as JSON, so it can never be `inf` or `nan`. Like an undefined ratio (§3.2), such a value is **missing**: `score_value` returns `None`, the value is not scored and cannot be flagged. Nothing is lost: a zero `cpc` baseline means zero cost, and `cost` has an absolute floor (1 currency unit), so the change is still caught on `cost`. The same applies to empty or non-finite inputs.

### 5.3 Flagging rule

A metric on a target date becomes an anomaly when **all** are true:

1. A baseline exists (§4) — else skip `INSUFFICIENT_HISTORY`.
2. The value is defined — else skip `UNDEFINED`.
3. The campaign passes the metric's **minimum-volume** rule (§5.4) — else skip `LOW_VOLUME`.
4. **|z| ≥ threshold** (default 3.5, D24).

### 5.4 Minimum-volume rules

The check uses **baseline averages** (not just today), so a campaign whose clicks collapse today is still checked.

| Metric | Checked only if | Default |
| --- | --- | --- |
| cost, clicks, impressions | baseline mean cost ≥ `min_cost` | 1 unit/day |
| ctr | baseline mean impressions ≥ `min_impressions_ctr` | 500/day |
| cpc | baseline mean clicks ≥ `min_clicks_cpc` | 20/day |
| conversions | baseline mean conversions ≥ `min_conversions` | 2/day |
| cvr, cpa | baseline mean clicks ≥ `min_clicks_cvr` **and** baseline mean conversions ≥ `min_conversions` | 30/day and 2/day |

Why: with 8 clicks a day, CVR swings between 0% and 25% by chance. Such swings are statistically "large" but carry no information.

---

## 6. Severity

### 6.1 Which direction is bad

| Metric | Spike | Drop |
| --- | --- | --- |
| cost | **bad** (budget leak) | **bad** (delivery stopped) |
| clicks | **bad** (junk traffic or overspend) | **bad** (delivery problem) |
| impressions | **bad** (targeting expanded) | **bad** (delivery problem) |
| ctr | good | **bad** (relevance problem) |
| cpc | **bad** (bids/competition) | good |
| conversions | good | **bad** (tracking or site problem) |
| cvr | good | **bad** |
| cpa | **bad** | good |

### 6.2 Severity rules

| Severity | Condition |
| --- | --- |
| **critical** | Rule `zero_conversion` (§7); **or** bad direction **and** (\|z\| ≥ 6 **or**, for cost/clicks/impressions/conversions, ratio ≥ 3 on a spike or ratio ≤ 0.2 on a drop) |
| **warning** | Bad direction and threshold ≤ \|z\| below the critical conditions |
| **info** | Good direction and \|z\| ≥ threshold |

Info alerts appear in-app only by default (FR-10 rule 4). The alert's severity is the highest of its anomalies (FR-19), **except that `cpa` and `cvr` never count** (§6.3).

### 6.3 CPA and CVR are evidence only (D26)

`cpa` and `cvr` are stored as anomalies like any other, but they never open an alert, never raise its severity and never lead its headline or send a notification. They appear on the alert as supporting evidence only when `cost`, `clicks`, `impressions` or `conversions` is also anomalous on the same campaign-day. If such an anchor is later retracted, they are detached from the alert; an alert whose only members would be `cpa`/`cvr` does not exist. `cpc` and `ctr` are unchanged, and the zero-conversion rule (§7) is unchanged. Reason: with few conversions the CPA and CVR baselines are tight, and ordinary count noise gives large z-scores; in the evaluation they matched 3 of 87 planted detections on `synthetic_v1` and none on the hold-out sets. Trade-off: a drop in conversion efficiency with normal volumes is not alerted; candidate v1.1 fix: count-aware tests.

---

## 7. Zero-conversion rule (tracking failure)

### 7.1 Rule
For target date `today − 1`, raise a **critical** anomaly (`metric = conversions`, `rule = zero_conversion`, `direction = drop`) when:

1. conversions on the day = 0,
2. baseline **mean** conversions ≥ `zero_conv_min_baseline` (default 3/day), using the same window selection as §4 but on days that are at least `conversion_lag_days + 1` old (so the baseline itself is settled),
3. clicks on the day ≥ `zero_conv_min_click_share` × baseline mean clicks (default 50%).

In code, the settled window is `select_baseline` called with target `day − (lag − 1)`, which only looks at days strictly before it, i.e. days ≤ `day − lag`. The anomaly's `baseline` is always the window **mean** (for the message "usually about N a day"), while `spread`, `spread_effective` and `z_score` use the configured method. If the general conversion rule has already flagged `(conversions, day)` in the same run, the zero-conversion rule adds nothing.

Condition 3 separates "traffic arriving but nothing recorded" (tracking or site failure) from "campaign stopped" (which the cost/clicks drop rules report).

### 7.2 Why these thresholds
If conversions behaved like a Poisson count with mean λ, the probability of a zero day by chance is e^(−λ):

| Baseline mean λ | P(zero by chance) |
| --- | --- |
| 2 | 13.5% |
| 3 | 5.0% |
| 5 | 0.67% |
| 8 | 0.034% |
| 12 | 0.0006% |

At λ = 3 the rule still fires on about 1 day in 20 by chance alone, and real conversion data is more variable than Poisson. So the alert is worded as a **possible** tracking problem, and the minimum baseline is configurable. Evaluation (§11) will check whether 3 or 5 gives a better balance.

### 7.3 Relationship with the general rule
When the general conversion rule later scores the same date (after the lag), the anomaly key `(campaign, date, conversions)` already exists. The general rule then **updates** that row only if conversions are no longer zero (late conversions arrived); if conversions remain at zero the zero-conversion anomaly stands. If late conversions bring the day back to normal, the anomaly is **retracted** (§8) and the alert says so.

---

## 8. Revisions and retractions

When re-ingest changes a day's values (FR-05), that date is **dirty** and is re-scored for every metric:

| Before | After re-scoring | Action |
| --- | --- | --- |
| No anomaly | Qualifies | Create anomaly (alert created/updated, notified per FR-19) |
| Anomaly active | Still qualifies | Update numbers; severity may change |
| Anomaly active | No longer qualifies | `status = retracted`; alert event `retracted`; if no active anomalies remain, alert `status = retracted` and an in-app note "Resolved after late data arrived" |

Nothing is deleted (DF-6).

---

## 9. Pseudocode — `score_campaign`

```text
function score_campaign(series, flagged, targets, settings, campaign):
    result = ScoreResult()
    for (metric, date) in targets:
        if not campaign.active_on(date): result.skip(metric, date, INACTIVE); continue
        x = value(series, metric, date)
        if x is undefined: result.skip(metric, date, UNDEFINED); continue

        window = select_baseline(series, metric, date, flagged, settings.W,
                                 settings.min_history, settings.max_excluded)
        if window is SKIP: result.skip(metric, date, INSUFFICIENT_HISTORY); continue

        if not passes_min_volume(metric, window, settings):
            result.skip(metric, date, LOW_VOLUME); continue

        b, s = centre_and_spread(values(window), settings.method)
        s_eff = max(s, floor(metric, b))
        z = (x − b) / s_eff
        r = x / b if b ≠ 0 else null

        if |z| ≥ settings.threshold:
            result.add(Anomaly(metric, date, x, b, s, s_eff, z, r,
                               direction(x, b), severity(metric, z, r, x, b),
                               rule=settings.method, window=window))
        elif (metric, date) was previously flagged:
            result.retract(metric, date)

    for date in zero_conversion_targets(targets):
        if zero_conversion_applies(series, date, settings, flagged):
            result.add_or_replace(ZeroConversionAnomaly(date, ...), severity=CRITICAL)

    return result
```

Properties tested with `hypothesis` (property-based tests):
- Multiplying every value of a metric by the same positive factor (e.g. a different currency) does not change its z-score or flag, unless an absolute floor is the binding spread.
- Adding the same constant to every value of one metric's series (window and target day) does not change its z-score, for either method, as long as the floor is not the binding spread.
- A series with no change never produces anomalies.
- The result never depends on rows after the target date (no look-ahead).

---

## 10. Worked examples

All numbers below are **constructed for illustration**; they are not results from any dataset.

### Example 1 — Spend spike (z-score method)
- Baseline: 14 clean days, mean **₹3,880**, sample σ **₹420**.
- Floor: max(0.05 × 3,880, 1) = 194 → s_eff = **420**.
- Yesterday: **₹12,400**.
- z = (12,400 − 3,880) ÷ 420 = 8,520 ÷ 420 ≈ **20.3**; ratio = 12,400 ÷ 3,880 ≈ **3.2**.
- |z| ≥ 3 → anomaly. Spend spike is a bad direction; |z| ≥ 6 and ratio ≥ 3 → **critical**.
- Headline: *"Spend is 3.2× the 14-day average for Campaign X (₹12,400 vs ₹3,880) on 16 Dec 2026."*

### Example 2 — Why the robust method exists
Baseline spend (₹), with one earlier unflagged spike of ₹11,800 hidden in it:

`3,700 · 3,900 · 3,800 · 4,100 · 3,600 · 3,950 · 3,850 · 4,000 · 3,750 · 3,900 · 11,800 · 3,800 · 4,050 · 3,700`

Target day: **₹9,000** (2.3× a normal day).

| | `zscore` | `mad` |
| --- | --- | --- |
| Centre | mean ≈ ₹4,421 (pulled up by the spike) | median = ₹3,875 |
| Spread | σ ≈ ₹2,128 (inflated) | MAD = 125 → 1.4826 × 125 ≈ ₹185 |
| Floor | 0.05 × 4,421 ≈ 221 → s_eff = 2,128 | 0.05 × 3,875 ≈ 194 → s_eff ≈ **194** (floor applies) |
| z | (9,000 − 4,421) ÷ 2,128 ≈ **2.15** → **missed** | (9,000 − 3,875) ÷ 194 ≈ **26.5** → **flagged** |

One contaminated day was enough to hide a 2.3× spike from the mean-based method. This is why `mad` is offered and will be compared in evaluation. (Normally the earlier spike would itself have been flagged and excluded, §2.4; this example shows the case where it wasn't, e.g. during the first weeks of history.)

### Example 3 — Zero conversions
- Baseline (settled days): conversions mean **12/day**, clicks mean **400/day**.
- Yesterday: **0 conversions**, **380 clicks** (95% of normal).
- Conditions: 0 conversions ✓; 12 ≥ 3 ✓; 380 ≥ 0.5 × 400 = 200 ✓ → **critical** `zero_conversion`.
- Under a Poisson assumption, P(0 | λ = 12) ≈ 0.0006%: almost certainly not chance.
- Headline: *"No conversions were recorded for Campaign X on 16 Dec 2026, although it got 380 clicks (it usually gets about 12 conversions a day). This may be a tracking problem."*

### Example 4 — Low volume skip
- Campaign with baseline clicks **8/day**, conversions **0.4/day**.
- Yesterday CVR = 2 ÷ 8 = 25% vs usual ≈ 5%.
- CVR requires baseline clicks ≥ 30 and conversions ≥ 2 → **skipped** (`LOW_VOLUME`). No alert.

### Example 5 — Not enough history
- Campaign launched 5 days ago → fewer than 7 clean days → all metrics **skipped** (`INSUFFICIENT_HISTORY`). Dashboard shows "Learning normal range (5 of 7 days)".

---

## 11. Expected false-alarm rate and tuning

### 11.1 Back-of-envelope rate
If daily values were bell-shaped and independent, P(|z| ≥ 3) ≈ 0.27% per check. One campaign has up to 8 metric checks per day:

8 checks × 30 days × 0.0027 ≈ **0.65 false alarms per campaign per month**

That is just under the target of ≤ 1 per campaign-month (PRD §8). Real ad data has weekly cycles and heavier tails, so the real rate will be higher; minimum-volume rules, the MAD option and grouping (several metrics → one alert) push it back down. The evaluation measures the real number instead of trusting this estimate.

### 11.3 Measured (PR-25)

The real rate is far above the estimate. At the first defaults (threshold 3.0, CPA/CVR alerting) the replay gave 1.8 to 3.75 false alarms per campaign-month. After D24 and D26 (threshold 3.5, CPA/CVR evidence only), on the four synthetic sets (details in the [evaluation report](../evaluation/evaluation-report.md)):

| Dataset | Precision | Recall (all / major) | False alarms per campaign-month | Median delay |
| --- | --- | --- | --- | --- |
| `synthetic_v1` | 36.4% | 87% / 86% | 0.77 | 1 |
| `synthetic_seasonal_v1` | 44.4% | 100% / 100% | 0.30 | 1 |
| `synthetic_small_v1` | 20.0% | 75% / 67% | 0.71 | 1 |
| `synthetic_shift_v1` | 35.7% | 100% / 100% | 1.07 | 1 |

The false-alarm target is met on three of four sets; **the 70% precision target is not met**. The conversions z-score pass no longer retracts a zero-conversion anomaly while the rule still holds (found by this evaluation).

### 11.2 Evaluation grid (FR-26)

| Parameter | Values tried |
| --- | --- |
| method | `zscore`, `mad` |
| window W | 7, 14, 28 |
| threshold | 2.5, 3.0, 3.5 |
| zero_conv_min_baseline | 3, 5 |

18 base combinations (× 2 zero-conversion settings = 36 points), each scored for precision, recall, F1, median detection delay and false alarms per campaign-month on each labelled dataset. Defaults are chosen from the results and recorded in the decision log.

---

## 12. Known limitations

| Limitation | Effect | Mitigation now | Later |
| --- | --- | --- | --- |
| **Weekly seasonality** | Weekends may look like drops | Measured in evaluation; MAD reduces impact | Same-weekday baseline (last 4 same weekdays) in v1.1 if needed |
| **Trends** (steady growth) | Baseline lags behind; mild false spikes | 14-day window adapts | Detrended baseline (e.g. linear fit) |
| **Planned changes** (sales, budget raises) | Expected alerts | Mute campaign (FR-21); exclusion cap | Read the account's change history |
| **Holidays / events** | Unusual but legitimate days | User dismisses or marks false positive | Holiday calendar input |
| **Correlated metrics** | Cost, clicks and CPC move together | Grouped into one alert (FR-19) | Root-cause ordering |
| **Many checks** | False alarms add up | Threshold 3, volume rules, evaluation | Per-campaign adaptive thresholds |
| **Very new campaigns** | No detection for 7 days | Clear UI state | Borrow a prior from similar campaigns |
| **Conversion ratios at low counts** | `cpa`/`cvr` gave critical alerts on ordinary count noise; now evidence only (D26), so a conversion-efficiency drop with normal volumes is **not alerted** | D26, risk R19 | Count-aware tests for ratio metrics (v1.1) |
| **Not a cause finder** | Says *what* changed, not *why* | "What to check" hints | v2 root-cause features |

---

## 13. Configuration summary

| Setting | Default | Range | Stored in |
| --- | --- | --- | --- |
| method | zscore | zscore, mad | `detection_settings.method` |
| window_days (W) | 14 | 7–56 | `window_days` |
| threshold | 3.5 | 2.0–5.0 | `threshold` |
| min_history_days | 7 | 5–W | `min_history_days` |
| max_excluded | 3 | fixed in v1 | code constant |
| conversion_lag_days | 2 | 0–7 | `conversion_lag_days` |
| relative floor | 5% of baseline | fixed in v1 | code constant |
| min-volume values | §5.4 | ≥ 0 | `min_*` columns |
| zero_conv_min_baseline | 3 | ≥ 0 | `zero_conv_min_baseline` |
| zero_conv_min_click_share | 0.5 | 0–1 | `zero_conv_min_click_share` |
| critical z | 6 | fixed in v1 | code constant |
| critical ratio | ≥ 3 spike / ≤ 0.2 drop | fixed in v1 | code constant |

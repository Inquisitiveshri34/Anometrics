# Anometrics — Alert Message Specification

> The exact wording, structure and formatting of every alert Anometrics sends: plain-language rules, message anatomy, number and date formatting, the template for each metric and direction, "what to check" hints, grouped and special-case messages, email and in-app layouts, and how templates are tested.

| Field | Value |
| --- | --- |
| Document | `docs/detection/alert-message-spec.md` |
| Version | 0.1 (draft) |
| Author | Diya Shrivastava |
| Last updated | 2026-12-17 |
| Code | `backend/anometrics/alerts/templates/` (pure functions; Jinja2 templates for email HTML/text) |
| Golden files | [`backend/tests/golden/alerts/`](../../backend/tests/golden/alerts/) (one per metric × direction, plus zero-conversion, grouped, persistent and update) |
| Related | [detection-method](detection-method.md) · [FR-10, FR-19](../requirements/functional-requirements.md#e4--alerts) · [NFR-05](../requirements/non-functional-requirements.md#nfr-05--explainability--p0) · [personas](../requirements/personas.md) |

---

## 1. Purpose and audience

The primary reader is **P1 Meera**: a business owner reading on her phone before work, who knows "spend" and "clicks" but not "z-score". A secondary reader is **P2 Arjun**, scanning many alerts quickly. **P3 Sana** wants the numbers behind them. One message must serve all three, which is why every alert has a **plain headline first** and **statistics last**.

## 2. Writing rules

| # | Rule | Good | Avoid |
| --- | --- | --- | --- |
| W1 | Lead with **what changed**, for **which campaign**, **by how much**, **compared with what** | "Spend is 3.2× the 14-day average for Campaign X (₹12,400 vs ₹3,880)." | "Anomaly detected in cost metric." |
| W2 | Everyday words in the headline; metric jargon only in brackets or details | "Cost per click rose to ₹42…" | "CPC z=7.4" |
| W3 | Use multiples for big increases (≥ 1.5×), percentages for smaller changes and for drops | "3.2× the average", "38% above", "62% below" | "+220%" (hard to read), "0.38× the average" |
| W4 | Always show **both** numbers (observed and usual) with units | "₹12,400 vs ₹3,880" | "₹12,400 (high)" |
| W5 | Say **"may"** when the cause is a guess | "This may be a tracking problem." | "Your tag is broken." |
| W6 | One **"What to check"** line: 2–3 concrete places to look, starting with the most likely | "Check recent budget or bid changes…" | Long checklists |
| W7 | No blame, no alarmist words | "Spend is unusually high" | "Disaster", "Urgent!!!" |
| W8 | Headline ≤ 160 characters where possible (fits a phone notification preview) | | |
| W9 | Statistics (method, window, z-score) only in the **Details** section | | |
| W10 | Consistent names: always the campaign and account names as synced from the source | | |

## 3. Message anatomy

| Part | Required | Content | Example |
| --- | --- | --- | --- |
| **Severity label** | Yes | Text + icon: `Critical` ▲, `Warning` ●, `Info` ◆ | Critical ▲ |
| **Headline** | Yes | W1 sentence for the most severe anomaly | Spend is 3.2× the 14-day average for Campaign X (₹12,400 vs ₹3,880) on 16 Dec 2026. |
| **Context line** | Yes | Account, campaign status, and other metrics in the alert | Account: Décor Store · Also unusual: clicks, cost per click |
| **What to check** | Yes (warning/critical) | 2–3 hints from §7 | Check recent budget or bid changes, new keywords or audiences… |
| **Other changes** | If grouped | One short line per other anomaly | Clicks were 2.1× the average (840 vs 400). |
| **Details** | Yes | Method, window dates, baseline days, usual value, spread, z-score, threshold | Compared with 14 days (2–15 Dec 2026) · average ₹3,880 · typical variation ₹420 · z-score 20.3 (alert at 3.0) |
| **Actions** | Yes | Links: View alert · View campaign chart · Mute campaign · Manage alert settings | |
| **Footer** (email) | Yes | Why you got this, how to change it | You get this because email alerts are on for Décor Store. Change settings: … |

## 4. Formatting rules

| Item | Rule | Examples |
| --- | --- | --- |
| Currency | Account currency symbol; no decimals at or above 100, two decimals below 100; Indian digit grouping for INR, standard grouping otherwise (locale from currency) | ₹12,400 · ₹1,24,000 · ₹42.50 · $3,880 |
| Counts | Thousands separators; fractional conversions shown with one decimal only if not whole | 2,950 clicks · 12 conversions · 3.5 conversions |
| Percentages (CTR, CVR) | One decimal; two decimals if under 1% | 4.1% · 0.35% |
| Multiples | One decimal, "×" sign | 3.2× |
| Percent change | Whole numbers, "above"/"below" words | 38% above · 62% below |
| Dates | Day month-abbreviation year, account time zone | 16 Dec 2026 |
| Date ranges | Compact | 2–15 Dec 2026 · 28 Nov – 11 Dec 2026 |
| Window words | `zscore` → "14-day average"; `mad` → "usual level over the last 14 days" | |
| z-score | One decimal, details only | z-score 20.3 |
| Campaign names | Truncate to 60 characters with "…" in subjects; full name in body | |
| Zero | Say "no" / "zero" in words in headlines | "No conversions were recorded…" |

Rounding is done **only** for display; stored values stay exact.

### 4.1 Choosing multiple vs percentage

```text
if direction == spike and ratio >= 1.5:   phrase = f"{ratio:.1f}× the {window_words}"
elif direction == spike:                  phrase = f"{round((ratio-1)*100)}% above the {window_words}"
elif observed == 0:                       phrase = "zero"    # special template
else:                                     phrase = f"{round((1-ratio)*100)}% below the {window_words}"
```

For ratio metrics (CTR, CPC, CVR, CPA), headlines use **"rose to X from a usual Y"** / **"fell to X from a usual Y"**, which reads more naturally than multiples of a rate.

---

## 5. Headline templates

Variables: `{campaign}`, `{date}`, `{obs}`, `{base}`, `{phrase}`, `{window_words}`, `{clicks}`, `{base_conv}`.

### 5.1 Volume metrics

| Metric | Direction | Template | Example |
| --- | --- | --- | --- |
| cost | spike | Spend is {phrase} for {campaign} ({obs} vs {base}) on {date}. | Spend is 3.2× the 14-day average for Campaign X (₹12,400 vs ₹3,880) on 16 Dec 2026. |
| cost | drop | Spend fell to {obs} for {campaign} on {date}, {phrase} ({base}). | Spend fell to ₹420 for Campaign X on 16 Dec 2026, 89% below the 14-day average (₹3,880). |
| clicks | spike | Clicks are {phrase} for {campaign} ({obs} vs {base}) on {date}. | Clicks are 2.1× the 14-day average for Campaign X (840 vs 400) on 16 Dec 2026. |
| clicks | drop | Clicks fell to {obs} for {campaign} on {date}, {phrase} ({base}). | |
| impressions | spike | Your ads were shown {phrase} for {campaign} ({obs} vs {base} impressions) on {date}. | |
| impressions | drop | Your ads were shown much less than usual for {campaign} on {date}: {obs} impressions, {phrase} ({base}). | |

### 5.2 Ratio metrics

| Metric | Direction | Template |
| --- | --- | --- |
| ctr | drop | Fewer people clicked your ads for {campaign} on {date}: click-through rate fell to {obs} from a usual {base}. |
| ctr | spike (info) | More people than usual clicked your ads for {campaign} on {date}: click-through rate rose to {obs} from a usual {base}. |
| cpc | spike | Each click cost more than usual for {campaign} on {date}: cost per click rose to {obs} from a usual {base}. |
| cpc | drop (info) | Clicks were cheaper than usual for {campaign} on {date}: cost per click fell to {obs} from a usual {base}. |

### 5.3 Conversion metrics

| Metric | Direction | Template |
| --- | --- | --- |
| conversions | drop | Conversions fell to {obs} for {campaign} on {date}, {phrase} ({base}). |
| conversions | spike (info) | Conversions were {phrase} for {campaign} on {date} ({obs} vs {base}). |
| cvr | drop | Fewer clicks turned into conversions for {campaign} on {date}: conversion rate fell to {obs} from a usual {base}. |
| cvr | spike (info) | More clicks than usual turned into conversions for {campaign} on {date}: conversion rate rose to {obs} from a usual {base}. |
| cpa | spike | Each conversion cost more than usual for {campaign} on {date}: cost per conversion rose to {obs} from a usual {base}. |
| cpa | drop (info) | Each conversion cost less than usual for {campaign} on {date}: cost per conversion fell to {obs} from a usual {base}. |

### 5.4 Zero-conversion rule

> No conversions were recorded for {campaign} on {date}, although it got {clicks} clicks (it usually gets about {base_conv} conversions a day). This may be a tracking problem.

Example: *No conversions were recorded for Campaign X on 16 Dec 2026, although it got 380 clicks (it usually gets about 12 conversions a day). This may be a tracking problem.*

---

## 6. Special cases

| Case | Wording |
| --- | --- |
| **Grouped alert** (FR-19) | Headline from the most severe anomaly (ties: cost > conversions > clicks > cpa > cpc > cvr > ctr > impressions). Then "Other changes the same day:" + one line per other anomaly using the same templates. |
| **Persistent change** (same metric and direction flagged on the previous 2+ days) | Append to headline: " This has continued for {n} days." |
| **Retracted** (late data, FR-07 rule 6) | In-app update: "Update: this alert no longer applies. Later data for {date} brought {metric_words} back to its usual range." No email. |
| **Severity increased** | Email subject prefix "Update:"; headline of the new most severe anomaly. |
| **Muted campaign** | No notification; in the alert list, label "Muted until {date}". |
| **Insufficient history** | No alert; campaign page shows "Learning normal range ({n} of {min} days)". |
| **Stale data** | Not an alert; a banner (FR-20). |

---

## 7. "What to check" library

Each anomaly type maps to 2–3 hints, most likely cause first. The **headline anomaly's** hints are used for the alert.

| Metric · direction | What to check |
| --- | --- |
| cost · spike | Check recent budget or bid changes, new keywords or audiences, and whether the campaign's daily budget was edited. |
| cost · drop | Check whether the campaign was paused, ran out of budget, or has ads disapproved; also check the account's billing status. |
| clicks · spike | Check for new keywords, broader matching or new placements, and look at search terms or placements for low-quality traffic. |
| clicks · drop | Check whether ads are still running, whether bids or budget were lowered, and whether targeting was narrowed. |
| impressions · spike | Check for broader targeting, new audiences or keywords, and any automatically applied recommendations. |
| impressions · drop | Check ad approval status, budget limits and recent targeting changes. |
| ctr · drop | Check whether ads are showing for less relevant searches or placements, and whether ad text or assets changed. |
| cpc · spike | Check bid or bidding-strategy changes and whether competition is higher (for example, a sale season). |
| conversions · drop | Check that your website's checkout or forms work, and that the conversion tracking tag still fires after recent site changes. |
| conversions · zero (rule) | Open your website and complete a test conversion; check that the conversion tag fires and that nothing in a recent site update, consent banner or checkout change blocks it. |
| cvr · drop | Check the landing page and checkout for errors or slowness, and whether traffic quality changed (see clicks and click-through rate). |
| cpa · spike | Check whether conversions dropped (tracking or site issue) or costs rose (bids, competition); the other changes listed in this alert usually show which. |
| Any · info | No action needed. You may want to find out what worked. |

---

## 8. Channel formats

### 8.1 Email

**Subject**

```text
[{Severity}] {campaign_short}: {subject_phrase}
```

| Anomaly | subject_phrase | Example subject |
| --- | --- | --- |
| cost spike | spend {ratio}× normal | [Critical] Campaign X: spend 3.2× normal |
| cost drop | spend {pct}% below normal | [Warning] Campaign X: spend 89% below normal |
| zero conversions | no conversions recorded | [Critical] Campaign X: no conversions recorded |
| conversions drop | conversions {pct}% below normal | [Warning] Campaign X: conversions 58% below normal |
| cpc spike | cost per click up to {obs} | [Warning] Campaign X: cost per click up to ₹42 |
| update | "Update: " + original | Update: [Critical] Campaign X: spend 3.2× normal |

**Body (plain-text version; HTML version mirrors it)**

```text
CRITICAL ▲  ·  Décor Store  ·  Campaign X

Spend is 3.2× the 14-day average for Campaign X (₹12,400 vs ₹3,880) on 16 Dec 2026.

What to check: Check recent budget or bid changes, new keywords or audiences, and whether
the campaign's daily budget was edited.

Other changes the same day:
• Clicks were 2.1× the 14-day average (840 vs 400).
• Each click cost more than usual: cost per click rose to ₹14.76 from a usual ₹9.70.

View alert:            https://<app>/alerts/5d2b…
View campaign chart:   https://<app>/campaigns/c9e…?metric=cost
Mute this campaign:    https://<app>/campaigns/c9e…/mute

Details
Compared with 14 days (2–15 Dec 2026) · average ₹3,880 · typical variation ₹420 ·
z-score 20.3 (alerts start at 3.0) · method: average and standard deviation

You get this email because email alerts are on for Décor Store.
Change alert settings: https://<app>/settings
```

HTML email rules: single column, max width 600 px, system fonts, severity shown as text + icon (not colour alone), links as buttons with descriptive text, no images required to understand the message, `lang="en"`, both HTML and plain-text parts sent.

### 8.2 In-app notification

| Element | Content |
| --- | --- |
| Title | Severity + campaign: "Critical · Campaign X" |
| Body | Headline (first 160 characters) |
| Time | Relative ("2 h ago") with absolute time on hover/focus |
| Click | Opens alert detail and marks read |

### 8.3 Alert detail page
Shows the full anatomy (§3), all anomalies in a table (metric, direction, observed, usual, change, z-score, severity), the trend chart for the headline metric, the event history, delivery status per channel and the status actions.

---

## 9. Template implementation

| Item | Choice |
| --- | --- |
| Engine | Plain Python functions for headlines (unit-testable strings); Jinja2 with autoescaping for email HTML/text layouts |
| Inputs | A `RenderContext` dataclass: account (name, currency, time zone), campaign (name), anomalies (from FR-09), settings (method, window), links |
| Output | `RenderedAlert(headline, what_to_check, other_lines, details, email_subject, email_text, email_html)` |
| Locale | English (en-IN number grouping for INR) in v1; strings collected in one module to allow translation later |
| Safety | Campaign names are user-controlled text → escaped in HTML; never used in URLs except as IDs |

## 10. Testing

| Test | What it checks |
| --- | --- |
| **Golden (snapshot) tests** | Each template × direction × severity renders exactly the expected text (files in `tests/golden/alerts/`) |
| **Completeness check** | Every rendered alert contains campaign, metric words, observed, usual value, window, date, severity, what-to-check (NFR-05) |
| **Length check** | Headlines ≤ 160 characters for campaign names ≤ 40 characters |
| **Formatting tests** | INR grouping (₹1,24,000), decimals below 100, percentages under 1%, fractional conversions |
| **Escaping test** | Campaign named `<script>alert(1)</script>` is escaped in HTML |
| **Readability review** | 10 sampled alerts read by a non-technical person; result recorded in the evaluation report |

### 10.1 Wording decisions made while implementing (PR-20)

| Topic | Decision |
| --- | --- |
| Persistent change | `n` counts the days in a row **including the alert day**; the suffix appears once the same metric and direction were also flagged on the 2 days before (n ≥ 3). |
| Zero observed value | Volume headlines say "fell to zero" (not "₹0"); the change reads "100% below". |
| Metrics without a row in §7 | A warning or critical change the table does not list (for example a click-through-rate spike) gets: "Check recent changes to budgets, bids, targeting and ads, and compare the other changes listed in this alert." Info alerts always get the "No action needed" line. |
| Links in emails | Campaign chart: `/campaigns/{id}?metric={headline metric}`; mute: `/campaigns/{id}?mute=1` (the campaign page opens the mute dialog for an unmuted campaign, or shows "Muted until …" with Change mute / End mute, and then removes `mute=1` from the URL). |
| Retracted alerts | No email (as specified); the in-app retraction text is not part of PR-20. |

## 11. Change control

Wording changes are made here first, then in the templates and golden files in the same PR. Each change notes which persona problem it fixes.

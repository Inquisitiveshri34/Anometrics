# Anometrics — Problem Statement

> Why Anometrics exists: the problem in detail, who has it, what it costs, why current habits fail to catch it, and what "solved" looks like.

| Field | Value |
| --- | --- |
| Document | `docs/03-problem-statement.md` |
| Version | 0.1 (draft) |
| Status | Draft — written before any code |
| Author | Diya Shrivastava |
| Last updated | 2026-12-17 |
| Related | [01-project-overview](01-project-overview.md) · [04-project-scope](04-project-scope.md) · [PRD](requirements/PRD.md) |

---

## 1. Background: how online ad money flows

Before the problem makes sense, it helps to see how an advertiser's money turns into results.

1. **Budget.** The advertiser sets a **daily budget** per campaign (for example ₹2,000/day). The ad platform may spend somewhat more or less on a given day, but averages out to the budget over time.
2. **Auction.** Every time someone searches or opens a page, the platform runs an **auction**. The advertiser's **bid** (set manually or by an automated **bidding strategy**) decides whether the ad is shown.
3. **Impression → click → cost.** When the ad is shown, that is an **impression**. When someone clicks, that is a **click**, and the advertiser pays roughly the **cost per click (CPC)**.
4. **Conversion.** When the visitor does the valuable thing (buys, signs up, calls), a small piece of code on the website called a **conversion tag** reports it back to the platform. That is a **conversion**.
5. **Optimisation loop.** Automated bidding uses the conversion data to decide how much to bid tomorrow. **If conversion data is wrong, bidding gets worse, not just reporting.**

Every step in this chain can break, and most breaks show up first as an **unusual number** in the daily metrics.

---

## 2. The problem

**Advertisers find out about budget leaks and tracking failures days after they start, because nobody compares every campaign's daily numbers against what is normal for that campaign.**

By the time the problem is noticed (usually in a weekly report or when the invoice arrives), the money has already been spent and the bidding system may already have learned from bad data.

### 2.1 Failure modes this project targets

| # | Failure mode | What happens in real life | How it shows in the daily numbers |
| --- | --- | --- | --- |
| F1 | **Budget typo** | Someone types ₹20,000 instead of ₹2,000 as a daily budget | **Spend** jumps to many times its normal level |
| F2 | **Bid or strategy change gone wrong** | A manual bid is raised too far, or a new bidding strategy over-bids while it "learns" | **CPC** and **spend** rise sharply; clicks may not rise as much |
| F3 | **Targeting expansion** | Broad match or a new audience lets ads show for irrelevant searches | **Impressions** and **clicks** jump; **CTR** and **conversion rate** fall |
| F4 | **Low-quality or invalid traffic** | A placement or partner site sends junk clicks | **Clicks** spike while **conversions** stay flat; **CVR** drops |
| F5 | **Conversion tag removed or broken** | A website redesign or deploy drops the tag; a consent banner change blocks it | **Conversions** fall to zero or near zero while clicks are normal |
| F6 | **Checkout or landing page outage** | The site is down or the form is broken | Clicks normal, **conversions** collapse |
| F7 | **Campaign paused or budget exhausted early** | Payment problem, policy issue, or a rule pauses a campaign by mistake | **Impressions, clicks and spend** drop sharply or vanish |
| F8 | **Sudden cost increase from competition** | Competitors raise bids (sale season) | **CPC** rises steadily, **CPA** rises |

F1, F2 and F5 are the most expensive because they are sudden and silent. They are the main targets for v1.

### 2.2 Why it is noticed late

| Reason | Explanation |
| --- | --- |
| **Reporting cadence** | Many small advertisers and agencies review performance weekly. A problem that starts on Monday is seen the next Monday. |
| **Too many campaigns** | An agency account manager may handle dozens of accounts and hundreds of campaigns. Looking at each daily is not realistic. |
| **No sense of "normal"** | A dashboard shows *what* the number is, not whether it is *unusual for this campaign*. ₹5,000 spend is normal for one campaign and a disaster for another. |
| **Totals hide parts** | Account-level totals can look fine while one campaign is leaking and another is under-delivering. |
| **Manual rules are brittle** | Ad platforms let users set fixed rules ("pause if spend > X"), but fixed thresholds must be chosen and maintained per campaign, and they break when budgets change. |
| **Tracking failures look like "a slow day"** | Zero conversions on one day can be read as bad luck instead of a broken tag. |
| **Explanations are technical** | Even when a tool flags something, a non-technical owner may not understand what it means or what to check. |

### 2.3 Cost of late detection (illustrative)

The following is a **made-up example** to show the shape of the cost. It is not data from any real account.

> A campaign normally spends ₹3,000/day. A budget typo raises its daily budget tenfold and spend rises to ₹15,000/day.
> - Caught the **same day**: about ₹12,000 wasted.
> - Caught after **one week**: about ₹84,000 wasted.
>
> A conversion tag breaks on a campaign that normally records 20 conversions/day.
> - The ad spend continues as normal, but the platform now sees zero results, so automated bidding may cut bids or shift budget to the wrong campaigns.
> - Every day of delay means lost sales data that cannot be recovered and a bidding system learning from wrong data.

The cost grows **linearly with days of delay**, which is why the **time to detection** matters more than anything else.

---

## 3. Who has this problem

| Group | Why they feel it | How often |
| --- | --- | --- |
| **Small-business owners** running their own ads | Their ad budget is a big share of marketing spend; no analyst on staff; checks ads when they have time | Every month or so something unusual happens; most goes unnoticed for days |
| **Agency account managers** | Responsible for many client accounts; reputation suffers if the client finds the problem first | Daily, across the portfolio |
| **In-house performance marketers / analysts** | Have the skills, but not the time to inspect every campaign; need to prove to managers that spend is under control | Daily |

Detailed personas are in [requirements/personas.md](requirements/personas.md).

---

## 4. Current alternatives and their gaps

| Alternative | What it does well | Gap |
| --- | --- | --- |
| **Manually checking the ad platform UI** | Full detail, no setup | Slow; relies on memory of "normal"; skipped on busy days |
| **Fixed automated rules in the ad platform** | Runs automatically | Needs a hand-picked threshold per campaign; no baseline; does not explain itself |
| **Custom scripts in the ad platform** | Flexible | Needs coding; each account maintained separately; no shared dashboard or alert history |
| **Spreadsheets with conditional formatting** | Familiar | Manual data refresh; breaks with many campaigns; no alerts |
| **Commercial monitoring tools** | Feature rich | Cost money; heavy for a small business; how they decide what is unusual is often hidden |

**The gap Anometrics fills:** an automatic, per-campaign sense of "normal", same-day alerts written in plain language, and an alert history, with the detection logic open and explainable.

---

## 5. Problem statement (formal)

> **Small advertisers and agency account managers** need a way to **learn the same day** when a campaign's spend, traffic or conversions move far outside **that campaign's normal range**, with a **plain-language explanation** of what changed, because today these problems are found days later in manual reviews, after the budget has already been wasted and automated bidding has learned from bad data.

**"How might we" form:**
How might we detect unusual daily changes in each campaign's spend, clicks and conversions automatically, and explain them so clearly that a non-technical owner knows what to check within minutes of reading the alert?

---

## 6. Root causes Anometrics addresses

| Root cause | Anometrics response |
| --- | --- |
| No automatic sense of "normal" per campaign | **Rolling baseline** per campaign and metric ([detection-method](detection/detection-method.md)) |
| Checks depend on a human remembering to look | **Scheduled daily jobs** for ingest and detection ([data-flow](architecture/data-flow.md)) |
| Fixed thresholds break when budgets change | **Relative thresholds** (z-score, ratio) that adapt as the baseline moves |
| Tracking failures mistaken for a slow day | **Dedicated zero-conversion rule** when the baseline says conversions are normally steady |
| Alerts are cryptic | **Alert message spec** with plain-language templates and "what to check" hints ([alert-message-spec](detection/alert-message-spec.md)) |
| No memory of past incidents | **Alert history** with acknowledge / dismiss / false-positive states |

---

## 7. What "solved" looks like

The problem is considered solved for v1 when:

1. A planted spend spike or conversion drop in the test data produces an alert **on the next scheduled run**.
2. The alert, read by someone with no analytics background, tells them **which campaign, which metric, how big the change is, compared with what** and **what to check first**.
3. Normal day-to-day noise does **not** produce a stream of alerts (false alarms are measured and kept low; see [evaluation in 02-project-description](02-project-description.md#6-evaluation-plan)).
4. Past alerts can be reviewed and marked as real or false, so the thresholds can be tuned.

Measurable versions of these are in the [PRD success metrics](requirements/PRD.md#8-success-metrics) and [acceptance criteria](requirements/acceptance-criteria.md).

---

## 8. Assumptions behind this problem statement

| ID | Assumption | How it will be checked |
| --- | --- | --- |
| A1 | Most costly problems show up first as a **sudden change in daily metrics** | Failure-mode table above; evaluation with planted anomalies |
| A2 | **Daily** granularity is enough to cut detection time from days to one day | Planned scope; hourly is a v2 idea |
| A3 | A campaign's **recent history** (2–4 weeks) is a fair picture of "normal" | Method comparison of 7/14/28-day windows in evaluation |
| A4 | Users prefer **fewer, clearer alerts** over many sensitive ones | Threshold tuning; false-positive marking feature |
| A5 | Plain-language explanations help non-technical users act faster | Explanation check in the evaluation plan (a non-technical reader reviews alerts) |

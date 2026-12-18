# Anometrics — Campaign Performance Dashboard with Anomaly Alerts

> A web app that pulls ad campaign data, shows it on a clean dashboard and warns the advertiser in plain language as soon as spend or conversions behave abnormally.

**Project:** Anometrics · **Status:** Planned · **Type:** Full-stack web app + scheduled data jobs · **Author:** Diya Shrivastava

---

## 1. Problem

Advertisers often find a **budget leak** or a **tracking failure** several days after it starts. Two examples: a bid change makes spend triple overnight, or a broken conversion tag makes conversions drop to zero. Ad platforms report the numbers, but someone still has to notice what changed. Small teams and agencies with many accounts rarely look at every campaign every day, so the problem shows up in the weekly report, after the money has already been spent.

## 2. Solution

The app checks every campaign every day and turns any unusual change into a short, readable alert.

| Stage | What happens |
| --- | --- |
| **1. Ingest** | A backend job calls the **Google Ads API** (test account) or loads a **public ads dataset**, handling **OAuth2**, **pagination** and **rate limits**. |
| **2. Store** | Data lands in **PostgreSQL** in `accounts`, `campaigns` and `daily_metrics` tables. |
| **3. Detect** | A **scheduled job** compares each day with a **rolling baseline** (for example a 14-day mean with a **z-score**) and flags anomalies in spend, clicks, CTR, CPC and conversions. |
| **4. Alert** | An **email or in-app notification** explains the issue, e.g. *"Spend is 3.2× the 14-day average for Campaign X."* |
| **5. Display** | An **Angular + TypeScript** dashboard shows KPIs, trends and an **alert history**. |

## 3. Users

| User | Need |
| --- | --- |
| **Advertiser / small-business owner** | Find out the same day when money is being wasted, without reading charts. |
| **Agency account manager** | Watch many campaigns at once and see which ones need attention first. |
| **Marketing analyst** | See the trend and baseline behind each alert, and dismiss false alarms. |

## 4. Goals

**Product goals**
- Flag a spend spike or a conversion drop on the **day the data arrives**, not days later.
- Make each alert **self-explanatory**: metric, campaign, size of the change and the baseline it was compared with.
- Keep **false alarms low** with tunable thresholds and a minimum-volume rule, so that very small campaigns don't trigger alerts.

**Engineering and career goals**
- Show **API integration** (OAuth2, pagination, rate limits), **SQL schema design** and **scheduled jobs** working end to end.
- Ship it properly: **FastAPI** backend, **auth**, **automated tests**, **Docker**, **GitHub Actions CI/CD** and a **Cloud Run** deployment.
- Show the ability to **explain a result to a non-technical client**, which the target job posting asks for.

## 5. Scope

**In scope (v1):** one data source, daily granularity, rule-based / z-score detection, email + in-app alerts, single-user login, dashboard with KPIs, trends and alert history.

**Out of scope (v1):** changing bids or budgets automatically, ML forecasting models, multi-platform ingestion (Meta, LinkedIn), real-time (hourly) data, billing.

## 6. Tech stack

Angular · TypeScript · FastAPI (Python) · PostgreSQL · Docker · GitHub Actions · Google Cloud Run · Google Ads API / public ads dataset

## 7. Success criteria

- Anomalies injected into a test dataset (spend spike, conversion drop) are flagged by the next scheduled run.
- Each alert names the campaign, the metric, the multiple or z-score, and the baseline window.
- One command (`docker compose up`) runs the whole stack locally; every push runs tests in CI; `main` deploys to Cloud Run.

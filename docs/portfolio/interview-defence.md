# Interview defence

Short answers with the evidence. Numbers come from [the evaluation report](../evaluation/evaluation-report.md) and the [release test report](../testing/release-test-report.md); if they change, change them here.

## The project in 30 seconds

A web app that ingests daily ad-campaign metrics, flags unusual days per campaign against a rolling baseline, writes one plain-language alert per campaign per day, sends it in-app and by email, and shows trends and history in an Angular dashboard. FastAPI, PostgreSQL, Angular, Cloud Run.

## Questions I expect

**Why z-score and not machine learning?**
It is explainable in one sentence ("3.4 times higher than the 14-day average"), needs no training data, and every alert can show its evidence. I compared it with median/MAD on four labelled datasets: z-score won on every one; MAD gave 1.5 to 31 times the false alarms at the same settings. ML would add opacity without evidence that it helps at this volume.

**How good is detection?**
At the defaults: median delay 1 day on all four sets; 0.30 to 1.07 false alarms per campaign-month; recall of all planted anomalies 75% to 100%; precision 20% to 44%. I aimed for 70% precision and **did not reach it**. Each set has only 3 to 15 anomalies, so one alert moves the number a lot, and the data is synthetic. I say that in the README.

**What did the evaluation change?**
Three decisions: the default threshold went from 3.0 to 3.5 (C at 3.0 still had 1.85 false alarms per campaign-month); CPA and CVR became evidence only (they matched a planted anomaly 3 times in 87 detections on the first set); a same-weekday baseline was deferred to v1.1. One real bug was found and fixed: a zero-conversion anomaly was retracted two days later by the ordinary pass (major recall on the seasonal set went from 67% to 100%).

**What is the cost of dropping CPA/CVR as triggers?**
A conversion-rate drop with normal volumes is no longer alerted; the planted checkout problem on `synthetic_v1` was found only that way (major recall 86% instead of 100%). I accepted it because those metrics produced most false alarms. It is documented as D26.

**Why synchronous SQLAlchemy?**
The workload is a daily batch plus a small dashboard API; synchronous code is simpler to test and reason about, and the measured API latency is far below the target.

**Why integer micros for money?**
Floats drift (I fixed a `-18631.460000000006` in a KPI response); integers are exact; format only at the edge.

**What does "unknown is not zero" mean?**
Missing data is not a zero. Zero rows are filled only after a successful fetch, only for enabled campaigns, only from their first active date. Otherwise an outage looks like a crash in spend.

**How do you keep users' data separate?**
Every route resolves the user's accounts first; another user's resource returns 404, not 403, so existence does not leak. A cross-account test suite covers the routes.

**What security work is in v1?**
Argon2id passwords, short JWT access tokens plus a rotating refresh cookie with reuse detection, lockout, CORS only for the app origin, `nosniff`/`same-origin`/`no-store` on API responses (HSTS in the cloud), CSP in the web image, masked recipient emails in API responses, no hashes or tokens in any response (tested), secrets in Secret Manager, deploy without a service-account key (Workload Identity), `pip-audit` and `npm audit` in CI. Google Ads access is read-only.

**How did you test accessibility?**
axe on the core pages (no serious or critical violations), keyboard-only E2E for acknowledging an alert and for the chart table toggle, a 360 px layout test, and Lighthouse accessibility scores (see the report for the measured values).

**What would you do next?**
Same-weekday baseline for seasonal data, a conversion-efficiency check with its own evidence threshold, a larger and more varied evaluation set (ideally a public dataset), and a daily digest.

## Things I would admit

- Precision target not met; evaluation is on synthetic data with few anomalies.
- Google Ads test accounts return no metrics, so the API path is proved with an offline fake, not with detection on live data.
- Load numbers in the report are from a local run unless the deployed run is recorded.

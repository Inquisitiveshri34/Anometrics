# Résumé entries

Every number below is measured; the source is in brackets. Pick one entry.

**Short (one line)**
Anometrics: ad-campaign anomaly detection with plain-language alerts (FastAPI, PostgreSQL, Angular, Cloud Run); 1-day median detection delay and 0.3 to 1.1 false alarms per campaign-month on labelled test data. [evaluation report]

**Standard (three bullets)**
- Built a full-stack app that ingests daily Google Ads or CSV campaign metrics, scores each campaign against a rolling z-score baseline and sends one grouped, plain-language alert per campaign per day in-app and by email (FastAPI, SQLAlchemy, PostgreSQL, Angular, Docker, Cloud Run).
- Evaluated 36 detector settings on four labelled synthetic datasets; the results moved the default threshold from 3.0 to 3.5 and made CPA/CVR evidence-only, and exposed a real bug (zero-conversion alerts retracted two days later; major recall 67% to 100% on seasonal data). Precision stayed at 20% to 44%, below my 70% target, and I documented why. [evaluation report]
- Tested with 677 backend tests (418 unit, 259 integration and acceptance), 246 frontend unit tests (92.6% statement coverage) and 57 E2E tests on Chromium, Firefox and WebKit, plus axe accessibility checks, a Lighthouse CI gate and a Locust load test (local p95 ≤ 24 ms); CI runs `pip-audit` and `npm audit`. [release test report]

**Detailed (for a project section)**
Designed the data model (money as integer micros, account-local dates), a pure detection module enforced by import-linter, and a read-only Google Ads source with retries and an offline fake. Added argon2id authentication with rotating refresh tokens, account-scoped access (404 for other users' resources), API security headers and masked recipient emails. Built an accessible Angular dashboard (keyboard-only workflow, chart table alternative, 360 px layout; Lighthouse accessibility 0.98 to 1.0) and a Cloud Run deployment with Cloud Scheduler and keyless GitHub Actions deploys. [release test report]

# Anometrics

Catch budget leaks and broken tracking the next morning, not next week.

## Problem

Advertisers often find a budget leak or a tracking failure several days after it starts. A bid change can triple spend overnight, or a broken conversion tag can drop conversions to zero. Ad platforms report the numbers, but someone still has to notice what changed. Small teams and agencies with many accounts rarely check every campaign every day, so the problem shows up in the weekly report, after the money is spent.

## What it does

- **Ingests** daily campaign metrics from the Google Ads API (test account) or from public/synthetic datasets.
- **Stores** them in PostgreSQL.
- **Detects** anomalies per campaign against a rolling baseline (z-score or median/MAD).
- **Alerts** in plain language, in-app and by email, with one alert per campaign per day.
- **Displays** KPIs, trends and alert history in an Angular dashboard.

## Status

**v1.0.0.** Ingest, detect, alert (in-app and email), alert workflow, settings, job status, the read-only Google Ads source, Cloud Run deployment, retention and an evaluation of the detector. Everything in the demo runs on synthetic data.

## How it works

1. **Ingest**: a daily job loads campaign metrics from the Google Ads API (read-only) or from a dataset described by a YAML manifest, and stores them in PostgreSQL (money as integer micros).
2. **Detect**: each campaign's metrics are scored against a rolling baseline (z-score by default, median/MAD optional) with minimum-volume and zero-conversion rules.
3. **Alert**: unusual metrics are grouped into one alert per campaign per day with a plain-language headline and "what to check", then delivered in-app and by email.
4. **Review**: the Angular dashboard shows KPIs, trends with the expected band, alert history, a status workflow, mutes, settings and job status.

## Evaluation headline

Measured on four labelled synthetic datasets at the default settings (z-score, 14-day window, threshold 3.5): median detection delay **1 day** on every set, **0.3 to 1.07 false alarms per campaign-month**, recall of all planted anomalies 75% to 100%, **precision 20% to 44%**. The 70% precision target is **not met**; the report explains why and what was traded off. Details: [evaluation report](docs/evaluation/evaluation-report.md).

![An alert detail: headline, what to check, the unusual metrics and the trend chart (synthetic data)](docs/assets/mvp-alert-detail.png)

## Quick start

```bash
cp .env.example .env     # set JWT_SIGNING_KEY and DEMO_PASSWORD
make up && make migrate && make seed-demo
```

Open <http://localhost:4200> and sign in as `sana@example.com` with your `DEMO_PASSWORD` (`demo-password-123` in the examples). Full steps: [local setup](docs/deployment/local-setup.md). Problems: [troubleshooting](docs/operations/troubleshooting.md).

## Live demo

_Add the URL after the first cloud deploy._ The hosted demo shows synthetic data only.

## Architecture

```
Cloud Scheduler (06:30 IST) ──▶ Cloud Run job: anometrics pipeline (ingest → detect → notify)
                                       │
Browser ──▶ Cloud Run: web (nginx, SPA, security headers) ──/api/──▶ Cloud Run: API (FastAPI)
                                       │                                  │
                                       └──────────────▶ PostgreSQL (managed, TLS) ◀┘
GitHub Actions ──(Workload Identity, no key)──▶ build · migrate job · deploy services · update job
```

Details: [`deploy/README.md`](deploy/README.md) and [`docs/deployment/`](docs/deployment/deployment-guide.md).

## Stack

Angular · TypeScript · FastAPI (Python) · PostgreSQL · Docker · GitHub Actions · Google Cloud Run · Google Ads API

## Run the backend

```bash
make bootstrap   # install backend dependencies with uv
make api-dev     # start the API with auto-reload on port 8000
```

Then open <http://localhost:8000/api/v1/docs> for the interactive API docs. Health check: `GET /api/v1/health`.

Quality gates: `make lint` (ruff, mypy, import-linter, ESLint, Prettier) and `make test` (pytest with coverage).

## Run everything with Docker

```bash
make up          # builds and starts PostgreSQL, the API, the Angular dev server and Mailpit
```

Then open <http://localhost:4200>. The API is on <http://localhost:8000/api/v1/docs> and the Mailpit inbox on <http://localhost:8025>. Use `make logs` to follow the logs and `make down` to stop the stack (the database volume is kept).

Frontend only: `cd frontend && npm start` (proxies `/api` to `http://localhost:8000`).

## Documentation

| For | Read |
| --- | --- |
| Using the dashboard | [User guide](docs/user-guide/user-guide.md), [FAQ](docs/user-guide/faq.md) |
| Running it | [Local setup](docs/deployment/local-setup.md), [Troubleshooting](docs/operations/troubleshooting.md), [Runbook](docs/operations/runbook.md) |
| Deploying it | [Deployment guide](docs/deployment/deployment-guide.md), [Configuration](docs/deployment/configuration.md), [Costs](docs/deployment/cost-and-quotas.md) |
| How it is built | [Architecture](docs/architecture/architecture.md), [Database](docs/architecture/database-design.md), [API](docs/architecture/api-design.md), [Detection method](docs/detection/detection-method.md) |
| What it must do | [PRD](docs/requirements/PRD.md), [Requirements](docs/requirements/), [Traceability matrix](docs/requirements/traceability-matrix.md) |
| Proof | [Evaluation report](docs/evaluation/evaluation-report.md), [Release test report](docs/testing/release-test-report.md), [Load test](perf/README.md) |
| Decisions and risks | [Decision log](docs/planning/decision-log.md), [Risk register](docs/planning/risk-register.md) |
| Portfolio | [Résumé entries](docs/portfolio/resume-entries.md), [Demo script](docs/portfolio/demo-script.md), [Interview defence](docs/portfolio/interview-defence.md) |

## Skills shown

Python (FastAPI, SQLAlchemy 2, Alembic, Typer), statistics for anomaly detection, PostgreSQL design, Angular (standalone components, signals), accessibility (WCAG AA, axe, keyboard), Playwright E2E on three engines, Docker, GitHub Actions, Google Cloud Run, Google Ads API, security headers and dependency audits, load and Lighthouse testing.

## Roadmap

v1.1 candidates (not in v1): same-weekday baseline for seasonal data (D25), a conversion-efficiency check that does not raise false alarms on its own, more ad platforms, a daily digest email. Anything else goes through the decision log.

## Author

Diya Shrivastava

## Licence

MIT. See [LICENSE](LICENSE).

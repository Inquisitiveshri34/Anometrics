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

MVP (v0.1.0): ingest, detect, alert and browse everything in the dashboard, on synthetic data. Email notifications, alert workflow, settings and the Google Ads source come next.

## Try it locally

```bash
make up          # PostgreSQL, API, Angular dev server, Mailpit
make migrate     # create the database tables
make seed-e2e    # load the synthetic_mini dataset, replay it, and create the demo users
```

Then open <http://localhost:4200> and sign in as `sana@example.com` (sees both demo accounts) or `meera@example.com` (sees only Décor Store) with the password `demo-password-123` (local only). To create your own user: `docker compose exec api anometrics users add you@example.com` then `... users link you@example.com --account ACC1`. The planted spike (Campaign X, 25 Jan 2026) shows on the overview, on the campaign chart and in the alert list; open it to see why it was raised.

![An alert detail: headline, what to check, the unusual metrics and the trend chart (synthetic data)](docs/assets/mvp-alert-detail.png)

## Live demo

_Placeholder: the URL is added after the first cloud deploy._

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

## Planned stack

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

See [`docs/`](docs/) for the project overview, requirements, architecture, detection method and the PR briefs.

## Author

Diya Shrivastava

## Licence

MIT. See [LICENSE](LICENSE).

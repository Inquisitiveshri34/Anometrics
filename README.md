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

In development.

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

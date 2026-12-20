# CLAUDE.md — Anometrics

This file is read by Claude Code at the start of every session. It describes the project, the rules that never change, and the conventions every PR follows.

## What Anometrics is

A web app that ingests daily ad-campaign metrics (Google Ads API test account, or CSV datasets described by a YAML manifest), stores them in PostgreSQL, detects anomalies per campaign against a rolling baseline (z-score or median/MAD), groups them into one alert per campaign per day, notifies users in-app and by email in plain language, and shows KPIs, trends and alert history in an Angular dashboard. Deployed on Google Cloud Run.

Author: Diya Shrivastava. Solo project. Repository: `github.com/Inquisitiveshri34/anometrics`.

## Where the truth lives

| Question | Document |
| --- | --- |
| What does this PR need to do? | `docs/briefs/PR-NN-*.md` (the brief you were given) |
| Requirements | `docs/requirements/functional-requirements.md`, `non-functional-requirements.md`, `acceptance-criteria.md` |
| Architecture and module rules | `docs/architecture/architecture.md` |
| Tables, columns, constraints, SQL | `docs/architecture/database-design.md` |
| Endpoints and payloads | `docs/architecture/api-design.md` |
| Detection maths and rules | `docs/detection/detection-method.md` |
| Alert wording | `docs/detection/alert-message-spec.md` |
| Dataset manifests | `docs/data/dataset-manifest-spec.md` |
| Google Ads API | `docs/data/google-ads-integration.md` |
| Decisions | `docs/planning/decision-log.md` |
| File-level PR plan | `docs/planning/PR_plan.md` |

If the brief and a design doc disagree, **the brief wins for this PR**; update the design doc in the same PR so they agree again.

## Non-negotiable rules

1. **Stay in scope.** Only create or change the files the brief lists, plus files you need for tests and fixtures. If something outside scope is needed, stop and say so.
2. **Locked acceptance tests.** Files under `backend/tests/acceptance/` and `frontend/e2e/tests/` that the brief provides are the contract. Copy them **verbatim**. Never edit, skip, xfail or weaken them to make them pass. If you believe a locked test is wrong, stop, explain exactly why, propose the smallest fix, and wait for the human to decide.
3. **Tests first.** Create the locked tests first, run them and see them fail, then implement.
4. **Everything green before you finish:** `make lint`, `make test`, and `bash scripts/verify/pr-NN.sh` for the current PR (and the previous PRs' verify scripts must still pass).
5. **No secrets** in code, tests, fixtures, logs or docs. Use `.env` (git-ignored) and `.env.example` (names only).
6. **No real client data.** Only synthetic data or the Google Ads test account.
7. **Read-only Google Ads.** Never write code that calls a mutate method.
8. **Pure modules stay pure.** `anometrics.detect` and `anometrics.alerts.templates` must not import the database, HTTP clients, SQLAlchemy, FastAPI or Google libraries (enforced by import-linter).
9. **Docs with code.** Update the docs listed in the brief and add a line to `CHANGELOG.md` under *Unreleased*.
10. **Small commits** with Conventional Commit messages (`feat(detect): …`, `test(ingest): …`, `docs(api): …`).

## Stack and versions

- Backend: Python ≥ 3.12, FastAPI, Pydantic v2, pydantic-settings, SQLAlchemy 2 (**synchronous**, psycopg 3), Alembic, Typer (CLI), structlog, numpy. Package manager: `uv`.
- Frontend: Angular (current major) with standalone components, signals, strict TypeScript; file names without the `.component` suffix (`overview-page.ts`, `.html`, `.css`, `.spec.ts`). E2E: Playwright + `@axe-core/playwright`.
- Database: PostgreSQL 16+.
- Infra: Docker Compose locally; Cloud Run services + a Cloud Run job + Cloud Scheduler in Google Cloud.

## Commands

| Command | Purpose |
| --- | --- |
| `make bootstrap` | Install backend (`uv sync`) and frontend (`npm ci`) dependencies |
| `make lint` | ruff, ruff format --check, mypy, lint-imports, ESLint, Prettier check |
| `make test-unit` | Backend unit tests (`-m "not integration"`) + frontend unit tests |
| `make test-int` | Backend integration + acceptance tests against PostgreSQL (`-m integration`) |
| `make test` | `test-unit` + `test-int` with coverage gates |
| `make up` / `make down` | Start / stop Docker Compose (db, api, web, mailpit) |
| `make migrate` | `alembic upgrade head` on the compose database |
| `make seed-demo` | Load `synthetic_mini` and replay it so the dashboard has alerts |
| `make seed-e2e` | Same as seed-demo plus E2E fixtures (users, failed run) |
| `make api-client` | Export OpenAPI to `openapi/openapi.json` and regenerate `frontend/src/app/core/api/schema.d.ts` |
| `make e2e` | Playwright tests against the running compose stack |
| `bash scripts/verify/pr-NN.sh` | Pre-merge verification for PR NN |

## Environment variables

| Variable | Default (local) | Added in |
| --- | --- | --- |
| `ANOMETRICS_ENV` | `local` (`local`, `ci`, `cloud`) | PR-02 |
| `LOG_LEVEL` | `INFO` | PR-02 |
| `DATABASE_URL` | `postgresql+psycopg://anometrics:anometrics@localhost:5432/anometrics` | PR-04 |
| `DATABASE_URL_TEST` | `postgresql+psycopg://anometrics:anometrics@localhost:5432/anometrics_test` | PR-04 |
| `APP_BASE_URL` | `http://localhost:4200` | PR-11 |
| `JWT_SIGNING_KEY` | (required outside tests) | PR-17 |
| `DISPLAY_TIME_ZONE` | `Asia/Kolkata` (time zone of the times in the stale-data banner) | PR-22 |
| `DEMO_PASSWORD` | `demo-password-123` (local/e2e only) | PR-17 |
| `MAIL_BACKEND` | `smtp` (`smtp`, `memory`, `failing`; last two for tests only) | PR-20 |
| `MAIL_HOST`, `MAIL_PORT`, `MAIL_FROM`, `MAIL_USERNAME`, `MAIL_PASSWORD`, `MAIL_USE_TLS` | mailpit: `localhost`, `1025`, `alerts@anometrics.local` | PR-20 |
| `MAIL_RETRY_BASE_SECONDS` | `2` (tests set `0`) | PR-20 |
| `GOOGLE_ADS_CLIENT_ID`, `GOOGLE_ADS_CLIENT_SECRET`, `GOOGLE_ADS_REFRESH_TOKEN`, `GOOGLE_ADS_LOGIN_CUSTOMER_ID`, `GOOGLE_ADS_USE_PROTO_PLUS` | — | PR-21 |
| `ANOMETRICS_GOOGLE_ADS_API_VERSION` | `v26` | PR-21 |
| `ANOMETRICS_GOOGLE_ADS_FAKE` | unset; path to a fake-script JSON (tests only; refused when `ANOMETRICS_ENV=cloud`) | PR-21 |
| `ANOMETRICS_BACKOFF_BASE_SECONDS` | `2` (tests set `0`) | PR-21 |

Settings live in `anometrics/core/config.py` as `Settings(BaseSettings)` with **no env prefix** (field `database_url` ↔ `DATABASE_URL`), returned by the cached `get_settings()`. Tests call `get_settings.cache_clear()` after changing environment variables.

## CLI contract (Typer app `anometrics.cli:app`, console script `anometrics`)

Tests drive the system through this CLI, so names and options must match exactly.

| Command | Options | Added in |
| --- | --- | --- |
| `version` | — | PR-02 |
| `db upgrade` / `db downgrade REV` | — | PR-04 |
| `data validate MANIFEST` | — | PR-05 |
| `data generate MANIFEST` | `--today DATE` (rolling manifests) | PR-24 |
| `ingest` | `--source dataset\|google_ads`, `--manifest PATH`, `--account EXTERNAL_ID`, `--as-of DATE`, `--from DATE`, `--to DATE` | PR-06 |
| `detect` | `--as-of DATE`, `--account EXTERNAL_ID` | PR-10 |
| `pipeline` | `--source dataset\|google_ads\|all`, `--manifest PATH`, `--as-of DATE` | PR-10 |
| `demo seed` | `--manifest PATH`, `--until DATE`, `--fixture e2e` | PR-10 (users in PR-17) |
| `users add EMAIL` | `--password TEXT`, `--admin` | PR-17 |
| `users link EMAIL` | `--account EXTERNAL_ID` (repeatable) | PR-17 |
| `accounts add` | `--google-ads CUSTOMER_ID` | PR-21 |
| `backfill` | `--account EXTERNAL_ID`, `--from DATE`, `--to DATE`, `--dry-run`, `--notify` | PR-22 |
| `retention run` | `--as-of DATE`, `--dry-run` | PR-24 |
| `evaluate` | `--manifest PATH`, `--grid default\|quick`, `--out DIR` | PR-25 |

Accounts are addressed on the CLI by their **external ID** (e.g. `ACC1` in datasets, the 10-digit customer ID for Google Ads). Dates are `YYYY-MM-DD`. Exit code 0 = success, 1 = handled failure (message printed), 2 = usage error.

**`--as-of D` semantics:** "pretend today is D in every account's time zone". The dataset source returns only rows with date < D; volume metrics are scored for D−1; conversion metrics for D−1−lag.

## Code layout and import rules

```
backend/anometrics/
  core/ (config, logging, clock, errors, money, timeutil, formatting, security)
  db/ (base, session, views, models/, migrations/)
  repositories/   sources/   datagen/   detect/ (PURE)   alerts/ (templates/ PURE, grouping, workflow, mailer)
  services/   jobs/   evaluation/   api/ (deps, errors, pagination, middleware, routers/, schemas/)
  main.py (create_app)   cli.py (Typer app)   demo.py
```

- `api` → `services`/`jobs` → `repositories`/`sources`/`detect`/`alerts` → `db`/`core`.
- `core` imports nothing from the rest of `anometrics`.
- All SQL lives in `repositories` (and `db/views.py`).
- `db/session.py` exposes cached `get_engine()` and `get_session_factory()`; tests clear these caches.

## Testing conventions

- **Unit tests:** `backend/tests/unit/`, no database, no network, fast.
- **Integration tests:** `backend/tests/integration/`, marked `@pytest.mark.integration`, use a real PostgreSQL database `anometrics_test` (created automatically).
- **Acceptance tests (locked):** `backend/tests/acceptance/test_prNN_*.py`, provided by the briefs, marked `integration` when they need the database.
- **Shared fixtures:** `backend/tests/conftest.py` and `backend/tests/helpers/` (these support files may evolve; the brief says when).
- **E2E (locked specs):** `frontend/e2e/tests/*.spec.ts`, using `test` and `expect` from `frontend/e2e/support/fixtures.ts`.
- Frontend elements used by E2E tests carry the `data-testid` values listed in the briefs. Never rename a test ID once it exists.
- Keyboard steps in E2E tests (`page.keyboard.press`) must first wait for their target with `expect(...).toBeAttached()` or `toBeVisible()`, because `page.goto` resolves before Angular renders.
- Deterministic: fixed seeds, injected clocks, no sleeping in tests (backoff bases set to 0 via env).

## Domain reminders

- Money is stored as integer **micros** (`BIGINT`); format only at the edges.
- `metric_date` is a `DATE` in the **account's time zone**.
- Ratios (CTR, CPC, CVR, CPA, ROAS) are never stored; they come from the `v_campaign_daily` view or `detect.metrics.value()`.
- "Unknown is not zero": gap-fill zero rows only after a **successful** fetch, only for `ENABLED` campaigns, only from `first_active_date`.
- One anomaly per `(campaign, date, metric)`; one alert per `(campaign, date)`.
- Requests for another user's account return **404**, never 403.

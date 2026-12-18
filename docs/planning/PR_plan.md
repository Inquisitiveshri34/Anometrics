# Anometrics — PR Plan

> The exact, file-level plan for every pull request from an empty repository to **v1.0.0**. For each of the 26 PRs: the goal, the branch, **every file added**, **every file modified and what changes in it**, **what is working when the PR merges**, and **how to test it** (automated tests to run, manual checks, expected results, and the acceptance criteria it closes).

| Field | Value |
| --- | --- |
| Document | `docs/planning/PR_plan.md` |
| Version | 0.1 (draft) |
| Author | Diya Shrivastava |
| Last updated | 2026-12-17 |
| Repository | `github.com/Inquisitiveshri34/anometrics` |
| Related | [development-plan](development-plan.md) · [backlog](backlog.md) · [acceptance-criteria](../requirements/acceptance-criteria.md) · [test-strategy](../testing/test-strategy.md) · [architecture](../architecture/architecture.md) |

---

## 0. Changes made while writing the Claude Code briefs (`docs/briefs/`)

The per-PR briefs are the implementation source of truth. They differ from this plan in four places:

| Change | Why |
| --- | --- |
| Playwright, axe and the E2E seed are set up in **PR-13** (not PR-16) | Every UI PR gets its own end-to-end tests |
| The `/notifications` endpoints, notifications panel and unread badge move to **PR-18** (from PR-12/PR-16) | They need a logged-in user (PR-17) |
| `anometrics demo seed --fixture e2e` becomes a **full reset and replay** from PR-18 on | Every E2E run starts from the same data (statuses, mutes, unread counts, settings, fresh emails) |
| PR-04 has 4 migrations (no separate DB-roles migration); alert tables are revision 0005 in PR-10; PR-24 adds revision 0006 (`retention` job type) | Simpler migration history |

## 1. How to read this plan

Each PR section has the same seven parts:

| Part | What it tells you |
| --- | --- |
| **Header** | Milestone, branch, backlog items (`AN-xxx`), stories, requirements, depends on, size |
| **Goal** | One sentence: why this PR exists |
| **Files added** | Every new file with its purpose |
| **Files modified** | Every existing file and exactly what changes in it |
| **Done by the end of this PR** | What works after merge, phrased so it can be checked |
| **How to test** | Commands to run, tests that must pass, manual checks with expected results |
| **Closes** | Acceptance criteria (AC-xx.y) and NFR checks this PR satisfies |

Conventions:

- Paths are relative to the repository root.
- `(new)` = file created by this PR; `(mod)` = file changed.
- Test file names are given exactly; each test file lists the behaviours it must cover.
- Frontend files follow the current Angular style (standalone components, no `.component` suffix in file names, e.g. `overview-page.ts` + `overview-page.html` + `overview-page.css` + `overview-page.spec.ts`).
- "CI green" means every job in `.github/workflows/ci.yml` passes on the PR.
- Every PR also updates `CHANGELOG.md` under **Unreleased**. That line is not repeated in each section.

## 2. Final repository layout (target at v1.0.0)

```
anometrics/
├── README.md · LICENSE · CHANGELOG.md · CONTRIBUTING.md · Makefile
├── .gitignore · .editorconfig · .env.example · docker-compose.yml
├── .github/
│   ├── pull_request_template.md · dependabot.yml
│   ├── ISSUE_TEMPLATE/{bug_report.yml, feature_request.yml}
│   └── workflows/{ci.yml, e2e.yml, deploy.yml}
├── backend/
│   ├── pyproject.toml · uv.lock · Dockerfile · .dockerignore · alembic.ini
│   ├── anometrics/
│   │   ├── main.py · cli.py
│   │   ├── core/        config · logging · clock · errors · money · timeutil · security
│   │   ├── db/          base · session · views · models/ · migrations/
│   │   ├── repositories/
│   │   ├── sources/     base · manifest · manifest.schema.json · csv_dataset · gaql · google_ads · google_ads_errors · backoff
│   │   ├── datagen/     profiles · generator · injection · lag · labels
│   │   ├── detect/      types · baseline · scoring · rules · severity · zero_conversion · engine
│   │   ├── alerts/      grouping · mailer · templates/
│   │   ├── services/    dashboard · alerts · settings · auth · status
│   │   ├── jobs/        context · locks · ingest · detect · notify · pipeline · backfill · retention
│   │   ├── evaluation/  replay · matching · metrics · grid · report
│   │   └── api/         deps · errors · pagination · middleware · routers/ · schemas/
│   ├── scripts/         export_openapi.py · build_traceability.py
│   └── tests/           conftest · factories · unit/ · integration/ · golden/ · fixtures/ · fakes/
├── frontend/
│   ├── package.json · angular.json · tsconfig*.json · eslint.config.js · .prettierrc · Dockerfile
│   ├── scripts/generate-api.mjs
│   ├── src/app/         core/ · shared/ · features/{login, overview, campaign, alerts, settings, jobs}
│   └── e2e/             playwright.config.ts · tests/ · support/
├── openapi/             openapi.json (committed API contract)
├── data/                README.md · manifests/ · labels/ · raw/ (git-ignored)
├── perf/                locustfile.py · README.md
├── deploy/              README.md · nginx.conf · cloudrun/ · scripts/
└── docs/                (this documentation set)
```

## 3. Summary of all PRs

| PR | Milestone | Branch | Title | Size | Depends on |
| --- | --- | --- | --- | --- | --- |
| PR-01 | M0 | `chore/repo-scaffold` | Repository scaffold and project hygiene | S | — |
| PR-02 | M0 | `ci/backend-skeleton` | Backend skeleton, quality gates, CI | M | PR-01 |
| PR-03 | M0 | `ci/frontend-skeleton` | Frontend skeleton, Docker Compose, frontend CI | M | PR-01 |
| PR-04 | M1 | `db/initial-schema` | Database models, migrations, calculated view | M | PR-02 |
| PR-05 | M1 | `data/manifest-validator` | Dataset manifest schema, validator, CSV adapter | M | PR-04 |
| PR-06 | M1 | `ingest/job` | Ingest job with upsert, lookback, gap-fill, locks | L | PR-05 |
| PR-07 | M2 | `data/synthetic-generator` | Synthetic data generator, anomaly injection, labels | L | PR-05 |
| PR-08 | M2 | `detect/scoring-core` | Pure baseline selection and scoring | M | PR-02 |
| PR-09 | M2 | `detect/rules-severity` | Volume rules, severity, zero-conversion, retractions | M | PR-08 |
| PR-10 | M2 | `detect/job-and-alerts` | Detect job, anomalies, grouped alerts, pipeline CLI | L | PR-06, PR-09 |
| PR-11 | M3 | `api/dashboard-endpoints` | Accounts, KPI, campaign and series endpoints | M | PR-10 |
| PR-12 | M3 | `api/alerts-endpoints` | Alert and notification endpoints, OpenAPI export | M | PR-11 |
| PR-13 | M4 | `web/app-shell` | Angular shell, routing, generated client | M | PR-03, PR-12 |
| PR-14 | M4 | `web/overview` | Overview page: KPI cards, campaign table | M | PR-13 |
| PR-15 | M4 | `web/trend-chart` | Trend chart with baseline band | L | PR-13 |
| PR-16 | M4 | `web/alerts` | Alert list, alert detail, notifications · **v0.1.0** | L | PR-14, PR-15 |
| PR-17 | M5 | `auth/login-and-scope` | Login, tokens, scope checks, cross-account tests | L | PR-16 |
| PR-18 | M5 | `alerts/workflow` | Alert status workflow, mutes, unread count | M | PR-17 |
| PR-19 | M5 | `settings/detection-and-channels` | Settings API and page, change history | M | PR-17 |
| PR-20 | M5 | `notify/email` | Alert templates, email delivery, golden tests | L | PR-18, PR-19 |
| PR-21 | M6 | `sources/google-ads` | Google Ads API adapter with retries and fakes | M | PR-06 |
| PR-22 | M6 | `ops/status-and-backfill` | Job status page, stale banner, backfill | M | PR-17, PR-21 |
| PR-23 | M7 | `deploy/cloud-run` | Production images, Cloud Run, Scheduler, deploy workflow | L | PR-22 |
| PR-24 | M7 | `ops/observability-retention` | Alerts on failures, retention, budget, live demo data | M | PR-23 |
| PR-25 | M8 | `eval/grid-and-report` | Evaluation command and report | L | PR-10, PR-07 |
| PR-26 | M8 | `release/v1-hardening` | E2E, accessibility, security, performance, docs · **v1.0.0** | L | all |

## 4. Dependency graph

```mermaid
flowchart LR
    P01[PR-01] --> P02[PR-02] & P03[PR-03]
    P02 --> P04[PR-04] --> P05[PR-05] --> P06[PR-06]
    P05 --> P07[PR-07]
    P02 --> P08[PR-08] --> P09[PR-09]
    P06 & P09 --> P10[PR-10] --> P11[PR-11] --> P12[PR-12]
    P03 & P12 --> P13[PR-13] --> P14[PR-14] & P15[PR-15]
    P14 & P15 --> P16[PR-16 · v0.1.0]
    P16 --> P17[PR-17] --> P18[PR-18] & P19[PR-19]
    P18 & P19 --> P20[PR-20]
    P06 --> P21[PR-21]
    P17 & P21 --> P22[PR-22] --> P23[PR-23] --> P24[PR-24]
    P07 & P10 --> P25[PR-25]
    P20 & P24 & P25 --> P26[PR-26 · v1.0.0]

    classDef rel fill:#FFF4CC,stroke:#C9A100,color:#6B5600
    class P16,P26 rel
```

## 5. Commands used throughout

These `make` targets are created in PR-01 to PR-03 and grow over time. Every "How to test" section refers to them.

| Command | What it runs | Added in |
| --- | --- | --- |
| `make bootstrap` | `uv sync` in `backend/`, `npm ci` in `frontend/` | PR-02 / PR-03 |
| `make lint` | ruff check + format check, mypy, import-linter, ESLint, Prettier check | PR-02 / PR-03 |
| `make test-unit` | `pytest -m "not integration"` + frontend unit tests | PR-02 / PR-03 |
| `make test-int` | Starts the test PostgreSQL container and runs `pytest -m integration` | PR-04 |
| `make test` | `test-unit` + `test-int` with coverage gates | PR-04 |
| `make up` / `make down` | `docker compose up -d --build` / `down` | PR-03 |
| `make migrate` | `alembic upgrade head` against the compose database | PR-04 |
| `make seed-demo` | Generates `synthetic_v1`, creates demo users/accounts, replays data up to "yesterday" | PR-10 (users added in PR-17) |
| `make api-client` | Exports OpenAPI and regenerates the TypeScript client | PR-12 |
| `make e2e` | Compose stack + Playwright tests | PR-16 |
| `make eval` | `anometrics evaluate --grid default` on all evaluation manifests | PR-25 |

## 6. Rules every PR follows

1. **Small and green.** `main` works after every merge; no half-finished feature is reachable from the UI (use a route guard or don't link it yet).
2. **Tests with the code.** A PR that adds behaviour adds the tests named in its section.
3. **Docs with the code.** Each PR updates the docs listed under *Files modified*.
4. **No secrets.** `.env` stays ignored; only `.env.example` changes.
5. **Migrations are reversible** unless marked otherwise, and each one is tested with `alembic downgrade -1 && alembic upgrade head` in CI.
6. **PR description** uses the template from PR-01: linked items, what changed, how it was tested, screenshots for UI, checklist.

---
## M0 — Foundation

### PR-01 — Repository scaffold and project hygiene

| Milestone | Branch | Backlog | Stories / FRs | Depends on | Size |
| --- | --- | --- | --- | --- | --- |
| M0 | `chore/repo-scaffold` | AN-001, AN-002 | NFR-11 | — | S |

**Goal.** Create an empty but well-organised repository so that every later PR has a home, a template and rules.

**Files added**

| File | Purpose |
| --- | --- |
| `README.md` (new) | Project name, one-line pitch, status badge placeholder, "Problem / What it does" (from `01-project-overview.md`), planned stack, links to `docs/`, author line |
| `LICENSE` (new) | MIT licence, © 2026 Diya Shrivastava |
| `CHANGELOG.md` (new) | Keep-a-Changelog format with an **Unreleased** section |
| `CONTRIBUTING.md` (new) | Branch naming (`type/short-name`), Conventional Commits, PR checklist, how to run checks locally |
| `.gitignore` (new) | Python (`__pycache__/`, `.venv/`, `.mypy_cache/`, `.pytest_cache/`, `.coverage`, `htmlcov/`), Node (`node_modules/`, `dist/`, `.angular/`), env (`.env`, `.env.*` except `.env.example`), data (`data/raw/`, `data/labels/public_*`), editors, OS files, Playwright (`test-results/`, `playwright-report/`) |
| `.editorconfig` (new) | UTF-8, LF, 4 spaces for Python, 2 spaces for TS/JSON/YAML/HTML/CSS, final newline |
| `.env.example` (new) | Variable names only, grouped: database, auth, Google Ads, email, app URLs (values are placeholders) |
| `Makefile` (new) | Placeholder targets `bootstrap`, `lint`, `test-unit`, `test`, `up`, `down` that print "added in PR-02/03" |
| `.github/pull_request_template.md` (new) | Sections: Linked items · What changed · How I tested · Screenshots · Checklist (tests, docs, no secrets, migration downgrade, CHANGELOG) |
| `.github/ISSUE_TEMPLATE/bug_report.yml` (new) | Fields: summary, steps, expected, actual, severity S1–S4, logs/run ID |
| `.github/ISSUE_TEMPLATE/feature_request.yml` (new) | Fields: story ID, problem, proposal, acceptance criteria |
| `.github/dependabot.yml` (new) | Weekly updates for `pip` (`/backend`), `npm` (`/frontend`), `github-actions` (`/`) |
| `backend/.gitkeep`, `frontend/.gitkeep`, `deploy/.gitkeep`, `data/raw/.gitkeep` (new) | Keep folders in Git until they have content |
| `data/README.md` (new) | Rule DH-1 (raw data never committed); "how to create datasets" section to be filled in PR-07 |

**Files modified**

| File | Change |
| --- | --- |
| `docs/*` | Moved into the repository unchanged (the documentation set already written) |

**Done by the end of this PR**
- The repository exists on GitHub with the docs, licence, templates and hygiene files.
- Branch protection on `main`: PR required, status checks required (enabled once CI exists in PR-02), linear history, no force pushes.
- Secret scanning and push protection are turned on in repository settings.

**How to test**

| # | Check | Expected result |
| --- | --- | --- |
| 1 | Create a file `.env` with a fake value and run `git status` | `.env` is not listed (ignored) |
| 2 | Create `data/raw/test.csv` and run `git status` | Not listed |
| 3 | Open a draft PR from a test branch | The PR template appears in the description box |
| 4 | Open "New issue" | Bug and feature forms are offered |
| 5 | Try to push directly to `main` | Rejected by branch protection |
| 6 | Try to push a commit containing a string shaped like a known token type (use GitHub's documented test pattern) | Push protection blocks it |
| 7 | Render `README.md` and `docs/` on GitHub | Links work; Mermaid diagrams render |

**Closes:** project hygiene for NFR-03 (secret scanning on), NFR-11 (conventions written down).

---

### PR-02 — Backend skeleton, quality gates and CI

| Milestone | Branch | Backlog | Stories / FRs | Depends on | Size |
| --- | --- | --- | --- | --- | --- |
| M0 | `ci/backend-skeleton` | AN-003, AN-004, AN-005 | NFR-07, NFR-09, NFR-11 | PR-01 | M |

**Goal.** A FastAPI app that starts, logs in JSON and is linted, type-checked and tested on every push.

**Files added**

| File | Purpose |
| --- | --- |
| `backend/pyproject.toml` (new) | Project metadata; Python ≥ 3.12; dependencies (`fastapi`, `uvicorn[standard]`, `pydantic`, `pydantic-settings`, `structlog`, `typer`); dev dependencies (`pytest`, `pytest-cov`, `hypothesis`, `httpx`, `ruff`, `mypy`, `import-linter`); `[tool.ruff]`, `[tool.mypy]` (strict on `anometrics`), `[tool.pytest.ini_options]` (markers `integration`, `e2e`; `--strict-markers`), `[tool.coverage]`, `[tool.importlinter]` contracts (§ below) |
| `backend/uv.lock` (new) | Locked dependency versions |
| `backend/anometrics/__init__.py` (new) | Package version `0.0.1` |
| `backend/anometrics/main.py` (new) | `create_app()` factory: FastAPI instance, title "Anometrics API", version, `/api/v1` prefix, includes health router, request-ID middleware |
| `backend/anometrics/cli.py` (new) | Typer app `anometrics` with `version` command (other commands added later) |
| `backend/anometrics/core/__init__.py` (new) | — |
| `backend/anometrics/core/config.py` (new) | `Settings(BaseSettings)`: `env` (`local`/`ci`/`cloud`), `log_level`, `database_url` (placeholder), `app_base_url`; loads `.env` locally |
| `backend/anometrics/core/logging.py` (new) | `configure_logging(settings)`: structlog JSON renderer, ISO UTC timestamps, `component` and `request_id`/`run_id` context vars |
| `backend/anometrics/core/clock.py` (new) | `Clock` protocol with `now()`; `SystemClock`; `FixedClock` for tests |
| `backend/anometrics/api/__init__.py` (new) | — |
| `backend/anometrics/api/middleware.py` (new) | Request-ID middleware (reads `X-Request-ID` or generates one; adds it to logs and response header) |
| `backend/anometrics/api/routers/__init__.py` (new) | — |
| `backend/anometrics/api/routers/health.py` (new) | `GET /health` → `{"status":"ok"}` |
| `backend/tests/__init__.py`, `backend/tests/conftest.py` (new) | `app` and `client` fixtures (httpx `AsyncClient` with ASGI transport), `FixedClock` fixture |
| `backend/tests/unit/test_health.py` (new) | `/health` returns 200 and the JSON body; response carries `X-Request-ID` |
| `backend/tests/unit/test_logging.py` (new) | A log call produces one JSON line with `timestamp`, `level`, `event`, `request_id` |
| `backend/tests/unit/test_clock.py` (new) | `FixedClock` returns the given time |
| `.github/workflows/ci.yml` (new) | Workflow on `pull_request` and `push` to `main`; job **backend-static** (uv sync, ruff check, ruff format --check, mypy, lint-imports) and job **backend-unit** (pytest unit with coverage XML upload); concurrency group per branch; Python version from `pyproject.toml` |

**Import-linter contracts** (in `pyproject.toml`), written now so they apply from the first module onward:
1. `anometrics.detect` and `anometrics.alerts.templates` must not import `anometrics.db`, `anometrics.repositories`, `anometrics.api`, `sqlalchemy`, `httpx`, `google`.
2. `anometrics.api` must not import `anometrics.repositories` or `anometrics.sources` (only via services/jobs).
3. `anometrics.core` must not import any other `anometrics.*` package.

**Files modified**

| File | Change |
| --- | --- |
| `Makefile` (mod) | Real `bootstrap` (backend part), `lint` (backend part), `test-unit` (backend part), `api-dev` (`uv run uvicorn anometrics.main:create_app --factory --reload`) |
| `README.md` (mod) | "Run the backend locally" section |
| `docs/testing/test-strategy.md` (mod) | Note the exact pytest markers and the import-linter contracts |

**Done by the end of this PR**
- `make api-dev` serves `http://localhost:8000/api/v1/health`.
- `http://localhost:8000/docs` shows the OpenAPI UI with one endpoint.
- Every push runs backend lint, types, import contracts and unit tests.
- `main` branch protection now requires `backend-static` and `backend-unit`.

**How to test**

| # | Command / action | Expected result |
| --- | --- | --- |
| 1 | `make bootstrap && make lint` | No errors |
| 2 | `make test-unit` | 3 test files pass; coverage report printed |
| 3 | `make api-dev`, then `curl -i localhost:8000/api/v1/health` | `200`, body `{"status":"ok"}`, header `X-Request-ID` present |
| 4 | Check the server console | One JSON log line per request with `request_id` |
| 5 | Temporarily add `import sqlalchemy` inside `anometrics/detect/__init__.py` (create the file) and run `make lint` | import-linter fails with contract 1 → revert |
| 6 | Push the branch | Both CI jobs green; protection lists them as required |

**Closes:** NFR-07 (gates in place), NFR-09 (structured logging foundation), NFR-11 (lint/type/format).

---

### PR-03 — Frontend skeleton, Docker Compose and frontend CI

| Milestone | Branch | Backlog | Stories / FRs | Depends on | Size |
| --- | --- | --- | --- | --- | --- |
| M0 | `ci/frontend-skeleton` | AN-006, AN-007 | NFR-08, NFR-11 | PR-01 | M |

**Goal.** An Angular app and a one-command local stack, with frontend checks in CI.

**Files added**

| File | Purpose |
| --- | --- |
| `frontend/package.json`, `frontend/package-lock.json` (new) | Angular (current major), TypeScript, ESLint (angular-eslint), Prettier, unit test runner; scripts `start`, `build`, `test`, `lint`, `format:check` |
| `frontend/angular.json` (new) | Project `anometrics-web`; dev server proxy config; budgets (initial ≤ 500 kB warning, 700 kB error) |
| `frontend/tsconfig.json`, `frontend/tsconfig.app.json`, `frontend/tsconfig.spec.json` (new) | `strict: true`, `noImplicitOverride`, `noPropertyAccessFromIndexSignature`, strict templates |
| `frontend/eslint.config.js` (new) | angular-eslint recommended + template accessibility rules |
| `frontend/.prettierrc`, `frontend/.prettierignore` (new) | Formatting rules |
| `frontend/proxy.conf.json` (new) | `/api` → `http://localhost:8000` (or `http://api:8000` inside compose) |
| `frontend/src/index.html`, `frontend/src/main.ts`, `frontend/src/styles.css` (new) | Bootstrap app; base CSS variables (colours, spacing, focus ring) |
| `frontend/src/app/app.ts`, `app.html`, `app.css` (new) | Root standalone component with `<router-outlet>` and a placeholder "Anometrics" heading |
| `frontend/src/app/app.config.ts` (new) | `provideRouter`, `provideHttpClient(withFetch())` |
| `frontend/src/app/app.routes.ts` (new) | Single route to a placeholder home |
| `frontend/src/app/app.spec.ts` (new) | Renders the heading |
| `frontend/Dockerfile` (new) | `dev` stage only for now (Node image, `npm ci`, `ng serve --host 0.0.0.0`) |
| `backend/Dockerfile` (new) | `dev` stage: Python slim, `uv sync`, `uvicorn --reload` |
| `backend/.dockerignore`, `frontend/.dockerignore` (new) | Exclude caches, `node_modules`, `.venv` |
| `docker-compose.yml` (new) | Services: `db` (PostgreSQL 16+, volume `pgdata`, health check `pg_isready`), `api` (backend dev stage, depends on healthy db, port 8000, mounts `backend/`), `web` (frontend dev stage, port 4200), `mailpit` (ports 1025/8025) |

**Files modified**

| File | Change |
| --- | --- |
| `.github/workflows/ci.yml` (mod) | New jobs **frontend-static** (npm ci, lint, format check, `ng build`) and **frontend-unit** (unit tests, coverage); job **compose-build** (`docker compose build`) |
| `Makefile` (mod) | Frontend parts of `bootstrap`, `lint`, `test-unit`; `up`, `down`, `logs` |
| `README.md` (mod) | "Run everything with Docker" section |
| `docs/requirements/non-functional-requirements.md` (mod) | NFR-08 verification line points to `make up` |

**Done by the end of this PR**
- `make up` starts Postgres, API, Angular dev server and mailpit; `http://localhost:4200` shows the placeholder page; `http://localhost:4200/api/v1/health` reaches the API through the proxy.
- CI runs frontend lint, format, build, unit tests and builds the compose images.

**How to test**

| # | Command / action | Expected result |
| --- | --- | --- |
| 1 | `make lint && make test-unit` | Backend and frontend both pass |
| 2 | `make up && docker compose ps` | 4 services running; `db` healthy |
| 3 | Open `http://localhost:4200` | Placeholder "Anometrics" page |
| 4 | Open `http://localhost:4200/api/v1/health` | `{"status":"ok"}` via the proxy |
| 5 | Open `http://localhost:8025` | Mailpit inbox (empty) |
| 6 | `make down` | All containers stop; `pgdata` volume kept |
| 7 | Push | CI: 5 jobs green |

**Closes:** NFR-08 (one-command local start, first version).

---

## M1 — Data foundation

### PR-04 — Database models, migrations and calculated view

| Milestone | Branch | Backlog | Stories / FRs | Depends on | Size |
| --- | --- | --- | --- | --- | --- |
| M1 | `db/initial-schema` | AN-010, AN-011 | FR-05, FR-06, DF-1, NFR-02 | PR-02 | M |

**Goal.** The PostgreSQL schema from [database-design](../architecture/database-design.md) exists as SQLAlchemy models and reversible Alembic migrations, testable against a real database.

**Files added**

| File | Purpose |
| --- | --- |
| `backend/alembic.ini` (new) | Alembic config; script location `anometrics/db/migrations` |
| `backend/anometrics/db/__init__.py` (new) | — |
| `backend/anometrics/db/base.py` (new) | `DeclarativeBase` with naming convention for constraints; `uuid_pk()` helper (`gen_random_uuid()`); timestamp mixin |
| `backend/anometrics/db/session.py` (new) | Engine and `sessionmaker` from `settings.database_url`; `session_scope()` context manager |
| `backend/anometrics/db/models/__init__.py` (new) | Imports all models for Alembic autogenerate |
| `backend/anometrics/db/models/users.py` (new) | `User`, `RefreshToken`, `LoginAttempt` |
| `backend/anometrics/db/models/accounts.py` (new) | `Account`, `UserAccount` |
| `backend/anometrics/db/models/campaigns.py` (new) | `Campaign` with `status` CHECK, `first_active_date`, `status_changed_on` |
| `backend/anometrics/db/models/metrics.py` (new) | `DailyMetric` (composite PK, CHECKs ≥ 0, `is_filled`, `revision`, `last_run_id`) |
| `backend/anometrics/db/models/settings.py` (new) | `DetectionSettings` (all defaults and range CHECKs), `SettingsHistory` |
| `backend/anometrics/db/models/jobs.py` (new) | `JobRun` (parent/child, counts, status CHECK) |
| `backend/anometrics/db/views.py` (new) | SQL text of `v_campaign_daily` and a read-only mapped selectable |
| `backend/anometrics/db/migrations/env.py`, `script.py.mako` (new) | Alembic environment using `Settings` |
| `backend/anometrics/db/migrations/versions/20270101_0001_users_auth.py` (new) | users, refresh_tokens, login_attempts (+ unique `lower(email)` index) |
| `backend/anometrics/db/migrations/versions/20270101_0002_accounts_settings.py` (new) | accounts, user_accounts, detection_settings, settings_history |
| `backend/anometrics/db/migrations/versions/20270101_0003_campaigns_metrics.py` (new) | campaigns, daily_metrics, `v_campaign_daily` |
| `backend/anometrics/db/migrations/versions/20270101_0004_job_runs.py` (new) | job_runs + indexes; FK `daily_metrics.last_run_id` |
| `backend/anometrics/db/migrations/versions/20270101_0005_db_roles.py` (new) | Creates `anometrics_app` role grants (SELECT/INSERT/UPDATE/DELETE on tables; no DDL) — skipped when the role does not exist locally |
| `backend/tests/integration/__init__.py`, `backend/tests/integration/conftest.py` (new) | Session-scoped test database (created per pytest worker), runs `alembic upgrade head`, transaction-per-test rollback fixture |
| `backend/tests/factories.py` (new) | `make_user`, `make_account`, `make_campaign`, `make_metrics(series=...)` |
| `backend/tests/integration/test_migrations.py` (new) | `upgrade head` → `downgrade base` → `upgrade head` succeeds; every table from the design exists; view exists |
| `backend/tests/integration/test_schema_constraints.py` (new) | Negative clicks rejected; duplicate `(campaign_id, metric_date)` rejected; bad `status` rejected; `detection_settings` threshold 9 rejected; deleting a campaign with metrics is blocked (RESTRICT); deleting a user cascades to `user_accounts` |
| `backend/tests/integration/test_view_ratios.py` (new) | CTR/CPC/CVR/CPA/ROAS computed correctly; division by zero gives `NULL` |

**Files modified**

| File | Change |
| --- | --- |
| `backend/pyproject.toml` (mod) | Add `sqlalchemy`, `alembic`, `psycopg[binary]` |
| `backend/anometrics/core/config.py` (mod) | `database_url` required; `database_url_test` for integration tests |
| `backend/anometrics/cli.py` (mod) | `anometrics db upgrade` / `db downgrade` wrappers |
| `.github/workflows/ci.yml` (mod) | New job **backend-integration** with a `postgres` service container; runs `pytest -m integration`; runs migration round-trip |
| `Makefile` (mod) | `migrate`, `test-int`, `test` |
| `docker-compose.yml` (mod) | `api` runs `alembic upgrade head` on start in local env only |
| `docs/architecture/database-design.md` (mod) | Record final revision file names in §8 |

**Done by the end of this PR**
- `make migrate` creates the full v1 schema except the alert-related tables (anomalies, alerts, alert_events, notifications, campaign_mutes), which arrive in PR-10.
- Constraints and the calculated view behave as designed, proven against real PostgreSQL in CI.

**How to test**

| # | Command / action | Expected result |
| --- | --- | --- |
| 1 | `make up && make migrate` | Alembic reaches head with 5 revisions |
| 2 | `docker compose exec db psql -U anometrics -c '\dt'` | Tables: users, refresh_tokens, login_attempts, accounts, user_accounts, detection_settings, settings_history, campaigns, daily_metrics, job_runs |
| 3 | `docker compose exec db psql -U anometrics -c '\dv'` | `v_campaign_daily` |
| 4 | `make test-int` | `test_migrations`, `test_schema_constraints`, `test_view_ratios` pass |
| 5 | Manually: insert one metric row with impressions 0 and query the view | `ctr` is `NULL` |
| 6 | Push | **backend-integration** job green |

**Closes:** schema basis for FR-05, FR-06; DF-1 (ratios only in the view).

---

### PR-05 — Dataset manifest schema, validator and CSV adapter

| Milestone | Branch | Backlog | Stories / FRs | Depends on | Size |
| --- | --- | --- | --- | --- | --- |
| M1 | `data/manifest-validator` | AN-012, AN-013 | US-06, FR-04 | PR-04 | M |

**Goal.** Any dataset described by a valid manifest can be read as a stream of `MetricRow`s; invalid manifests fail early with clear messages.

**Files added**

| File | Purpose |
| --- | --- |
| `backend/anometrics/sources/__init__.py` (new) | — |
| `backend/anometrics/sources/base.py` (new) | `AccountInfo`, `CampaignInfo`, `MetricRow` dataclasses (frozen, slots); `SourceAdapter` protocol (`list_accounts`, `list_campaigns`, `fetch_daily_metrics`) |
| `backend/anometrics/sources/manifest.schema.json` (new) | JSON Schema from [dataset-manifest-spec §11](../data/dataset-manifest-spec.md#11-json-schema-excerpt), complete |
| `backend/anometrics/sources/manifest.py` (new) | `load_manifest(path)`, `validate_manifest(manifest, check_file=True)` implementing V1–V11; `ManifestError` with `code`, `path`, `message`; `Manifest` typed model |
| `backend/anometrics/sources/csv_dataset.py` (new) | `CsvDatasetSource(manifest, as_of: date | None)`: column mapping, money → micros, conversions `Decimal`, `as_of` filtering (rows `< as_of`), lag-snapshot column selection (if present), campaign/account info from manifest |
| `backend/anometrics/core/money.py` (new) | `to_micros(Decimal)`, `from_micros(int)` with half-even rounding |
| `backend/tests/fixtures/datasets/tiny_valid.yaml`, `tiny_valid.csv` (new) | 1 account, 2 campaigns, 20 days |
| `backend/tests/fixtures/datasets/invalid_*.yaml` (new) | One file per validation rule failure (missing `column_map.date`, bad time zone, start > end, bad anomaly date, duplicate rows CSV, lag profile sum ≠ 1, checksum mismatch) |
| `backend/tests/unit/sources/test_manifest_validation.py` (new) | Each V-rule raises the right code and JSON-path-like location |
| `backend/tests/unit/sources/test_csv_dataset.py` (new) | Mapping, micros conversion, extra columns warned, `as_of` filtering, row order irrelevant |
| `backend/tests/unit/core/test_money.py` (new) | Round trip; half-even; zero |

**Files modified**

| File | Change |
| --- | --- |
| `backend/pyproject.toml` (mod) | Add `pyyaml`, `jsonschema` |
| `backend/anometrics/cli.py` (mod) | `anometrics data validate <manifest>`: prints OK or the list of errors; exit code 1 on failure |
| `docs/data/dataset-manifest-spec.md` (mod) | Link to the schema file; note any field renamed during implementation |

**Done by the end of this PR**
- `anometrics data validate` works for valid and invalid manifests.
- `CsvDatasetSource` produces correct `MetricRow`s, including simulated "today".

**How to test**

| # | Command / action | Expected result |
| --- | --- | --- |
| 1 | `make test-unit` | New validation, CSV and money tests pass |
| 2 | `uv run anometrics data validate tests/fixtures/datasets/tiny_valid.yaml` | `OK: tiny_valid (1 account, 2 campaigns, 40 rows)` |
| 3 | `uv run anometrics data validate tests/fixtures/datasets/invalid_missing_date.yaml` | Exit code 1; `column_map.date: required` |
| 4 | Edit one byte of `tiny_valid.csv`, validate again | `CHECKSUM_MISMATCH` |

**Closes:** AC-06.2, AC-06.3 (validation parts of US-06).

---

### PR-06 — Ingest job with upsert, lookback, gap-fill and locks

| Milestone | Branch | Backlog | Stories / FRs | Depends on | Size |
| --- | --- | --- | --- | --- | --- |
| M1 | `ingest/job` | AN-014 – AN-018 | US-05 (dataset part), US-06, US-07, US-08, US-09, US-27; FR-04 – FR-06, FR-17, FR-23 | PR-05 | L |

**Goal.** One command loads data idempotently into the database, records each run, corrects revised days and fills true zero days.

**Files added**

| File | Purpose |
| --- | --- |
| `backend/anometrics/core/timeutil.py` (new) | `local_today(tz, clock)`, `yesterday(tz, clock)`, `date_range(start, end)`; validates IANA names |
| `backend/anometrics/core/errors.py` (new) | `AnometricsError(code, message)` base; codes used by ingest (`AUTH_FAILED`, `QUOTA_EXHAUSTED`, `CHECKSUM_MISMATCH`, `SOURCE_ERROR`, …) |
| `backend/anometrics/repositories/__init__.py` (new) | — |
| `backend/anometrics/repositories/accounts.py` (new) | `upsert_account(info)`, `get_active_accounts()`, creates default `detection_settings` row |
| `backend/anometrics/repositories/campaigns.py` (new) | `upsert_campaigns(account_id, infos, as_of_date)` (sets `status_changed_on` on change), `enabled_campaigns_on(date)`, `update_first_active_date()` |
| `backend/anometrics/repositories/metrics.py` (new) | `upsert_daily_metrics(rows, run_id)` using the `ON CONFLICT … WHERE IS DISTINCT FROM … RETURNING` statement; returns dirty `(campaign_id, date)` pairs; `gap_fill(account_id, start, end, run_id)` |
| `backend/anometrics/repositories/jobs.py` (new) | `start_run(...)`, `finish_run(...)`, child runs, counters |
| `backend/anometrics/jobs/__init__.py` (new) | — |
| `backend/anometrics/jobs/context.py` (new) | `RunContext` (run ID, clock, settings, logger bound with `run_id`) |
| `backend/anometrics/jobs/locks.py` (new) | `advisory_lock(session, job_type, account_id)` context manager using `pg_try_advisory_lock`; raises `LockNotAcquired` |
| `backend/anometrics/jobs/ingest.py` (new) | `IngestJob.run(source, accounts=None, start=None, end=None)`: plan per account time zone (default lookback from settings), lock, fetch, one transaction per account (metadata sync → upsert → gap-fill only if fetch succeeded), child `job_runs`, returns `IngestResult(dirty_dates)` |
| `backend/tests/unit/core/test_timeutil.py` (new) | "Yesterday" for `Asia/Kolkata`, `America/Los_Angeles`, `Pacific/Auckland`, `Europe/London` around a DST change, using `FixedClock` |
| `backend/tests/integration/jobs/test_ingest_dataset.py` (new) | Loads `tiny_valid` with `as_of`; rows and micros correct; accounts/campaigns created with `source = dataset` |
| `backend/tests/integration/jobs/test_ingest_idempotency.py` (new) | Running 3× → identical tables, `revision` unchanged, 3 `job_runs` rows |
| `backend/tests/integration/jobs/test_ingest_revision.py` (new) | Changed conversions on re-fetch → value updated, `revision` +1, date reported dirty |
| `backend/tests/integration/jobs/test_gap_fill.py` (new) | Missing date after success → filled zero row (`is_filled = true`); after failure → nothing; paused campaign → nothing; before first active day → nothing |
| `backend/tests/integration/jobs/test_metadata_sync.py` (new) | Rename keeps ID; status change sets `status_changed_on` |
| `backend/tests/integration/jobs/test_locks.py` (new) | Second concurrent run on the same account → `skipped_locked` |
| `backend/tests/integration/jobs/test_ingest_partial_failure.py` (new) | Exception injected for account 2 of 3 → accounts 1 and 3 committed; 2 `failed`; parent run `partial` |
| `backend/tests/fakes/fake_source.py` (new) | `FakeSource` implementing `SourceAdapter` with scripted rows and failures |

**Files modified**

| File | Change |
| --- | --- |
| `backend/anometrics/cli.py` (mod) | `anometrics ingest --source dataset --manifest PATH [--as-of DATE] [--account ID] [--from DATE --to DATE]`; prints a summary table (accounts, rows read, upserted, filled, status) |
| `backend/anometrics/core/logging.py` (mod) | Helper to bind `run_id` and `account_id` |
| `docs/architecture/data-flow.md` (mod) | Steps 2–4 updated with function names |
| `docs/requirements/acceptance-criteria.md` (mod) | Mark AC IDs closed by this PR in a "Status" note (optional) |

**Done by the end of this PR**
- `anometrics ingest` loads any valid dataset, as of any simulated day, safely and repeatably.
- Every run is recorded; revised days are tracked; zero days are filled only when they are known zeros.

**How to test**

| # | Command / action | Expected result |
| --- | --- | --- |
| 1 | `make test` | All new unit and integration tests pass; coverage gates met |
| 2 | `make up && make migrate` then `docker compose exec api anometrics ingest --source dataset --manifest tests/fixtures/datasets/tiny_valid.yaml --as-of 2026-01-15` | Summary shows 1 account, rows up to 14 Jan, status `succeeded` |
| 3 | Run the same command again | `rows_upserted = 0`, same table contents |
| 4 | `psql -c "select status, rows_upserted from job_runs order by started_at desc limit 3"` | Parent + child rows, latest with 0 upserts |
| 5 | Run ingest in two terminals at once for the same account | One run shows `skipped_locked` |

**Closes:** AC-06.1, AC-06.4, AC-07.1, AC-07.2, AC-08.1 – AC-08.3, AC-09.1, AC-27.1, AC-27.2; NFR-02 (ingest part).

---
## M2 — Detection

### PR-07 — Synthetic data generator, anomaly injection and labels

| Milestone | Branch | Backlog | Stories / FRs | Depends on | Size |
| --- | --- | --- | --- | --- | --- |
| M2 | `data/synthetic-generator` | AN-020, AN-021, AN-022 | US-28, FR-25 | PR-05 | L |

**Goal.** Reproducible, realistic synthetic datasets with planted anomalies and a ground-truth labels file.

**Files added**

| File | Purpose |
| --- | --- |
| `backend/anometrics/datagen/__init__.py` (new) | — |
| `backend/anometrics/datagen/profiles.py` (new) | `Profile` dataclass (base impressions, trend, noise CV, CTR, CPC, CPC noise, CVR, AOV, daily budget); loads named profiles from the manifest |
| `backend/anometrics/datagen/generator.py` (new) | `generate(manifest) -> GeneratedDataset`: per campaign per day impressions (trend × weekday × log-normal noise), clicks (binomial), CPC (log-normal), cost with 2× budget cap, conversions (binomial), value; uses `numpy.random.Generator(PCG64(seed))` only |
| `backend/anometrics/datagen/injection.py` (new) | One function per anomaly type: `budget_spike`, `cpc_spike`, `traffic_junk`, `ctr_drop`, `zero_out`, `conv_drop`, `delivery_stop`, `level_shift`, `gradual_drift`; applied in manifest order |
| `backend/anometrics/datagen/lag.py` (new) | Applies `lag_profile` to produce `conv_revealed_d0…d3` columns |
| `backend/anometrics/datagen/labels.py` (new) | Writes `labels.csv` (one row per anomaly × expected metric) |
| `backend/anometrics/datagen/writer.py` (new) | Writes CSV with stable column order and `\n` line endings; computes SHA-256; writes checksum back into the manifest (preserving comments/order) |
| `data/manifests/synthetic_v1.yaml` (new) | Full main dataset: 3 accounts, 12 campaigns, 120 days, 15 anomalies covering every type |
| `data/manifests/synthetic_mini.yaml` (new) | 2 accounts × 3 campaigns × 45 days, 4 anomalies (budget spike, zero-out, CPC spike, delivery stop) — used by CI and E2E |
| `data/labels/synthetic_v1.labels.csv`, `data/labels/synthetic_mini.labels.csv` (new) | Committed ground truth (small files) |
| `backend/tests/unit/datagen/test_determinism.py` (new) | Same manifest + seed → identical checksum twice (AC-28.1); different seed → different |
| `backend/tests/unit/datagen/test_generator_shape.py` (new) | Weekday effect visible (Sunday mean < Wednesday mean by roughly the multiplier); budget cap respected; no negatives; clicks ≤ impressions |
| `backend/tests/unit/datagen/test_injection.py` (new) | Each type changes exactly the intended metrics on the intended days (e.g. `zero_out` sets conversions 0, leaves clicks) |
| `backend/tests/unit/datagen/test_lag.py` (new) | Revealed columns sum to the final value; d0 ≤ d1 ≤ d2 ≤ final |
| `backend/tests/unit/datagen/test_labels.py` (new) | One label row per expected metric; dates and IDs match the manifest (AC-28.2) |

**Files modified**

| File | Change |
| --- | --- |
| `backend/pyproject.toml` (mod) | Add `numpy`, `ruamel.yaml` (comment-preserving checksum write-back) |
| `backend/anometrics/cli.py` (mod) | `anometrics data generate <manifest>` (writes CSV to `data/raw/`, labels to `data/labels/`, checksum into the manifest) |
| `backend/anometrics/sources/csv_dataset.py` (mod) | When `--as-of` is set and `conv_revealed_dN` columns exist, return conversions as revealed at that date |
| `data/README.md` (mod) | How to generate each dataset; table of datasets and purposes |
| `docs/data/dataset-manifest-spec.md` (mod) | Final column names for lag snapshots |

**Done by the end of this PR**
- `anometrics data generate data/manifests/synthetic_v1.yaml` produces the same file every time.
- Replaying with `--as-of` shows late conversions arriving over the following days, like the real API.

**How to test**

| # | Command / action | Expected result |
| --- | --- | --- |
| 1 | `make test-unit` | All datagen tests pass |
| 2 | `uv run anometrics data generate data/manifests/synthetic_v1.yaml` twice; `sha256sum data/raw/synthetic_v1.csv` each time | Same hash; manifest checksum equals it |
| 3 | `uv run anometrics data validate data/manifests/synthetic_v1.yaml` | OK |
| 4 | Ingest with `--as-of 2026-03-03`, then `--as-of 2026-03-05`; query conversions for 2026-03-02 on a non-anomalous campaign | Value increases between the two replays (lag) |
| 5 | Open `data/labels/synthetic_v1.labels.csv` | Rows for A01…A15 with expected metrics |

**Closes:** AC-28.1, AC-28.2.

---

### PR-08 — Pure baseline selection and scoring

| Milestone | Branch | Backlog | Stories / FRs | Depends on | Size |
| --- | --- | --- | --- | --- | --- |
| M2 | `detect/scoring-core` | AN-023, AN-024, AN-025 | US-10, FR-07 | PR-02 | M |

**Goal.** The mathematical core of detection, with no database or network access, proven by unit and property tests.

**Files added**

| File | Purpose |
| --- | --- |
| `backend/anometrics/detect/__init__.py` (new) | Public API exports |
| `backend/anometrics/detect/types.py` (new) | `Metric` enum (8 metrics), `Direction`, `Method`, `SkipReason`, `DayRow` (one day's counts + `is_filled`), `DetectionSettings` (pure copy of DB settings), `BaselineWindow`, `Score` |
| `backend/anometrics/detect/metrics.py` (new) | `value(row, metric)` computing ratios from counts; returns `None` when undefined |
| `backend/anometrics/detect/baseline.py` (new) | `select_baseline(series, metric, target_date, flagged, settings, campaign_activity)` per [detection-method §4.1](../detection/detection-method.md#41-algorithm): clean days, exclusion cap 3, 2W look-back, inactive/pre-activity days excluded, `INSUFFICIENT_HISTORY` |
| `backend/anometrics/detect/scoring.py` (new) | `centre_and_spread(values, method)`, `floor(metric, centre)` (5% relative + absolute floors table), `score(x, window_values, metric, method) -> Score` (z, ratio, direction, spread, effective spread) |
| `backend/tests/unit/detect/conftest.py` (new) | Series builders: `flat(n, v)`, `noisy(n, mean, sd, seed)`, `with_spike(...)` |
| `backend/tests/unit/detect/test_metrics_values.py` (new) | Ratios; `None` on zero denominators |
| `backend/tests/unit/detect/test_baseline.py` (new) | Exactly W clean days; fewer but ≥ min history; < min history → skip; flagged excluded up to 3, 4th re-admitted; paused days and pre-activity days excluded; undefined ratio days excluded; never looks past `target − 2W` |
| `backend/tests/unit/detect/test_scoring_zscore.py` (new) | Worked example 1 (mean 3,880, σ 420, x 12,400 → z ≈ 20.29, ratio ≈ 3.20); floor not binding |
| `backend/tests/unit/detect/test_scoring_mad.py` (new) | Worked example 2 (contaminated baseline): z-score ≈ 2.15 (missed), MAD z ≈ 26.5 with floor binding |
| `backend/tests/unit/detect/test_floors.py` (new) | Flat series → floor used; ratio `None` when baseline 0 |
| `backend/tests/unit/detect/test_properties.py` (new) | Hypothesis properties P1–P7 from [test-strategy §5.2](../testing/test-strategy.md#52-property-based-tests-hypothesis) |

**Files modified**

| File | Change |
| --- | --- |
| `backend/pyproject.toml` (mod) | Coverage gate for `anometrics/detect` ≥ 90% (`fail_under` via a per-package check script) |
| `docs/detection/detection-method.md` (mod) | Link each section to its module/function |

**Done by the end of this PR**
- `from anometrics.detect import select_baseline, score` works on plain Python data.
- The two worked examples in the detection document are executable tests.

**How to test**

| # | Command / action | Expected result |
| --- | --- | --- |
| 1 | `uv run pytest tests/unit/detect -q` | All pass in a few seconds |
| 2 | `uv run pytest tests/unit/detect --hypothesis-show-statistics` | Each property runs its examples with no failures |
| 3 | `uv run pytest --cov=anometrics/detect --cov-report=term-missing tests/unit/detect` | ≥ 90% lines |
| 4 | `make lint` | import-linter confirms `detect` imports nothing from db/api/network |

**Closes:** AC-10.1 (scoring part), AC-10.2, AC-10.4, AC-12.2; property guarantees for NFR-07.

---

### PR-09 — Volume rules, severity, zero-conversion rule and retractions

| Milestone | Branch | Backlog | Stories / FRs | Depends on | Size |
| --- | --- | --- | --- | --- | --- |
| M2 | `detect/rules-severity` | AN-026 – AN-029 | US-11, US-12, US-14; FR-07 (rules 5–6), FR-08, FR-09, FR-18 | PR-08 | M |

**Goal.** Turn scores into decisions: what is skipped, what is flagged, how serious it is, and what gets withdrawn after revised data.

**Files added**

| File | Purpose |
| --- | --- |
| `backend/anometrics/detect/rules.py` (new) | `passes_min_volume(metric, window_rows, settings)`; flagging rule `|z| ≥ threshold` |
| `backend/anometrics/detect/severity.py` (new) | Direction-is-bad table; `severity(metric, direction, z, ratio)`: critical (z ≥ 6 or ratio ≥ 3 / ≤ 0.2 for volume & conversions), warning, info |
| `backend/anometrics/detect/zero_conversion.py` (new) | `zero_conversion_applies(series, date, settings, flagged)` using settled baseline days (≥ lag + 1 old), baseline ≥ 3/day, clicks ≥ 50% of normal |
| `backend/anometrics/detect/engine.py` (new) | `score_campaign(series, flagged, targets, settings, activity) -> ScoreResult` (anomalies, retractions, skips) per [detection-method §9](../detection/detection-method.md#9-pseudocode--score_campaign); `targets_for(run_date, tz, settings, dirty_dates)` implementing the lag schedule |
| `backend/tests/unit/detect/test_min_volume.py` (new) | Each metric just below / at / above its threshold; CVR on 8 clicks/day skipped (AC-12.1) |
| `backend/tests/unit/detect/test_severity.py` (new) | Every row of the direction table; critical by z; critical by ratio on spike and drop; info for good directions |
| `backend/tests/unit/detect/test_zero_conversion.py` (new) | Fires on example 3 (12/day baseline, 380 clicks) (AC-11.1); not when clicks are also 0 (AC-11.2); not on 0.4/day baseline (AC-11.3); uses only settled days in the baseline |
| `backend/tests/unit/detect/test_engine_targets.py` (new) | Volume metrics target yesterday; conversion metrics target yesterday − lag; dirty dates always included |
| `backend/tests/unit/detect/test_engine_retractions.py` (new) | Previously flagged day revised below threshold → retraction; still above → updated anomaly |
| `backend/tests/unit/detect/test_engine_end_to_end.py` (new) | Full 45-day series with a spike → exactly one cost anomaly on the spike day with all FR-09 fields set |

**Files modified**

| File | Change |
| --- | --- |
| `backend/anometrics/detect/types.py` (mod) | `Anomaly` dataclass with every FR-09 field; `Severity`, `Rule` enums |
| `backend/anometrics/detect/__init__.py` (mod) | Export `score_campaign`, `targets_for` |
| `docs/detection/detection-method.md` (mod) | Note any threshold tuned during implementation (and why) |

**Done by the end of this PR**
- `score_campaign` returns the complete, explainable result for one campaign, including skips with reasons and retractions.

**How to test**

| # | Command / action | Expected result |
| --- | --- | --- |
| 1 | `uv run pytest tests/unit/detect -q` | All pass |
| 2 | Coverage for `anometrics/detect` | ≥ 90% lines; every rule branch listed in test-strategy §4.1 has a named test |
| 3 | Read `test_engine_end_to_end.py` output with `-s` | Printed anomaly shows method, window dates, baseline days, z, ratio, severity |

**Closes:** AC-10.1 (severity part), AC-11.1 – AC-11.3, AC-12.1, AC-14.1 (field completeness at library level).

---

### PR-10 — Detect job, anomalies, grouped alerts and pipeline CLI

| Milestone | Branch | Backlog | Stories / FRs | Depends on | Size |
| --- | --- | --- | --- | --- | --- |
| M2 | `detect/job-and-alerts` | AN-030, AN-031 | US-14, US-16 (grouping); FR-09, FR-10 (in-app), FR-19 | PR-06, PR-09 | L |

**Goal.** Run detection over the database, store anomalies, group them into one alert per campaign-day and create in-app notifications — end to end from one command.

**Files added**

| File | Purpose |
| --- | --- |
| `backend/anometrics/db/models/alerts.py` (new) | `Anomaly`, `Alert`, `AlertEvent`, `Notification`, `CampaignMute` models (constraints and indexes from the design) |
| `backend/anometrics/db/migrations/versions/20270115_0006_alerts.py` (new) | anomalies, alerts, alert_events, notifications, campaign_mutes + partial indexes |
| `backend/anometrics/repositories/anomalies.py` (new) | `load_series(campaign_id, start, end)`, `flagged_days(campaign_id, before)`, `upsert_anomalies(...)`, `retract(...)` |
| `backend/anometrics/repositories/alerts.py` (new) | `upsert_alert_for(campaign_id, date)` (severity max, headline metric), `add_event(...)`, `alerts_needing_notification(...)` |
| `backend/anometrics/repositories/notifications.py` (new) | `create_in_app(alert_id, user_ids, severity)` with unique key (idempotent) |
| `backend/anometrics/repositories/settings.py` (new) | `get_settings(account_id) -> detect.DetectionSettings` |
| `backend/anometrics/alerts/__init__.py` (new) | — |
| `backend/anometrics/alerts/grouping.py` (new) | Pure: choose headline anomaly (severity, then metric priority cost > conversions > clicks > cpa > cpc > cvr > ctr > impressions); decide notify (new or severity increased) |
| `backend/anometrics/alerts/templates/__init__.py`, `headlines.py` (new) | **Minimal** headline renderer for in-app text (full templates arrive in PR-20) |
| `backend/anometrics/jobs/detect.py` (new) | `DetectJob.run(accounts, run_date, dirty_dates)`: lock per account, load settings/series/flagged, call `score_campaign`, persist anomalies + retractions, group to alerts, record events, return alerts to notify |
| `backend/anometrics/jobs/notify.py` (new) | `NotifyJob.run(alerts)`: in-app notifications for every linked user (email added in PR-20) |
| `backend/anometrics/jobs/pipeline.py` (new) | `PipelineJob.run(source)`: parent `job_runs` row; ingest → detect (with dirty dates) → notify; final status |
| `backend/anometrics/demo.py` (new) | `seed_demo(manifest, days)`: generate (if missing) → ingest+detect day by day up to "yesterday" using `--as-of` replay |
| `backend/tests/unit/alerts/test_grouping.py` (new) | Headline choice; severity max; notify only on new/increase (AC-16.2 logic) |
| `backend/tests/integration/jobs/test_detect_job.py` (new) | On a seeded series with a spike: one `cost` anomaly, one alert, one `created` event (AC-14.1 at DB level) |
| `backend/tests/integration/jobs/test_detect_idempotency.py` (new) | Detect 3× → no duplicate anomalies, alerts, notifications |
| `backend/tests/integration/jobs/test_grouping_db.py` (new) | cost + clicks + cpc on one day → exactly one alert, severity critical, 3 anomalies linked (AC-16.1) |
| `backend/tests/integration/jobs/test_retraction_flow.py` (new) | Re-ingest revises a flagged day → anomaly `retracted`, alert `retracted`, event logged |
| `backend/tests/integration/jobs/test_pipeline_mini.py` (new) | **Regression guard:** replay `synthetic_mini` → all 4 planted anomalies detected at default settings |

**Files modified**

| File | Change |
| --- | --- |
| `backend/anometrics/cli.py` (mod) | `anometrics detect [--account] [--date]`, `anometrics pipeline --source dataset --manifest … [--as-of]`, `anometrics demo seed --manifest … [--days]` |
| `backend/anometrics/jobs/ingest.py` (mod) | Return dirty dates in the shape the detect job needs |
| `Makefile` (mod) | `seed-demo` target (`anometrics demo seed --manifest data/manifests/synthetic_mini.yaml`) |
| `docs/architecture/data-flow.md` (mod) | Steps 5–7 point to `jobs/detect.py` and `jobs/notify.py` |
| `docs/architecture/database-design.md` (mod) | Final revision names |

**Done by the end of this PR**
- `anometrics pipeline` turns raw data into stored anomalies, grouped alerts and in-app notifications in one run.
- `make seed-demo` fills a local database with realistic history and alerts.
- CI proves the 4 planted anomalies in `synthetic_mini` are found.

**How to test**

| # | Command / action | Expected result |
| --- | --- | --- |
| 1 | `make test` | All tests pass, including `test_pipeline_mini.py` |
| 2 | `make up && make migrate && make seed-demo` | Summary lists days replayed, anomalies and alerts created |
| 3 | `psql -c "select metric_date, severity, headline from alerts order by metric_date"` | Alerts on the planted dates with readable headlines |
| 4 | `psql -c "select metric, rule, round(z_score,1), severity from anomalies where alert_id = '<id>'"` | Grouped anomalies with z-scores |
| 5 | Run `anometrics detect` again | "0 new anomalies, 0 new alerts" |

**Closes:** AC-10.3 (on `synthetic_mini`), AC-14.1, AC-16.1, AC-16.2 (logic, notifications are in-app only at this stage); NFR-02 (detect part).

---

## M3 — API

### PR-11 — Accounts, KPI, campaign and series endpoints

| Milestone | Branch | Backlog | Stories / FRs | Depends on | Size |
| --- | --- | --- | --- | --- | --- |
| M3 | `api/dashboard-endpoints` | AN-040, AN-041, AN-042 | US-20, US-21; FR-12, FR-13 | PR-10 | M |

**Goal.** Serve everything the overview and campaign pages need, with consistent errors and formatting.

**Files added**

| File | Purpose |
| --- | --- |
| `backend/anometrics/api/errors.py` (new) | Exception handlers mapping `AnometricsError`, validation errors and unknown errors to RFC 9457 problem details with `code` and `request_id` |
| `backend/anometrics/api/pagination.py` (new) | `Page[T]` response model; `page`, `page_size` (≤ 100) dependency |
| `backend/anometrics/api/deps.py` (new) | `get_session`, `get_clock`, **temporary** `get_scope` returning all account IDs (replaced by real auth in PR-17; marked `# TODO(PR-17)` and covered by a test that fails if `ANOMETRICS_ENV=cloud`) |
| `backend/anometrics/api/schemas/__init__.py`, `common.py` (new) | Shared field types (money with `_display`, ratio with `_display`, date range) |
| `backend/anometrics/api/schemas/accounts.py`, `kpis.py`, `campaigns.py`, `series.py` (new) | Response models matching [api-design §6.3–6.4](../architecture/api-design.md#63-accounts-and-kpis) |
| `backend/anometrics/api/routers/accounts.py` (new) | `GET /accounts`, `GET /accounts/{id}`, `GET /accounts/{id}/kpis`, `GET /accounts/{id}/campaigns` |
| `backend/anometrics/api/routers/campaigns.py` (new) | `GET /campaigns/{id}`, `GET /campaigns/{id}/series` |
| `backend/anometrics/services/__init__.py`, `dashboard.py` (new) | KPI aggregation (SQL sums; ratios from sums; previous period), campaign table, series with baseline band computed by `anometrics.detect` using current settings |
| `backend/anometrics/core/formatting.py` (new) | Display formatting for money (INR grouping, decimals rule), counts, percentages, dates |
| `backend/tests/unit/core/test_formatting.py` (new) | ₹12,400 · ₹1,24,000 · ₹42.50 · 4.1% · 0.35% · 16 Dec 2026 |
| `backend/tests/integration/api/test_accounts_api.py` (new) | List, get, 404 for unknown ID, problem-details shape |
| `backend/tests/integration/api/test_kpis_api.py` (new) | Values and previous period on a fixture; CPA from sums (AC-20.3); zero conversions → `null` + `"—"` (AC-20.2); default range = last 7 complete local days |
| `backend/tests/integration/api/test_series_api.py` (new) | Points ordered; baseline/band present after 7 days; `null` before; anomaly marker on the spike day; 400-day max range → 422 beyond |
| `backend/tests/integration/api/test_errors.py` (new) | 422 field paths; 500 hides internals; `request_id` echoed |

**Files modified**

| File | Change |
| --- | --- |
| `backend/anometrics/main.py` (mod) | Register routers and error handlers; CORS for `http://localhost:4200` |
| `backend/anometrics/repositories/metrics.py` (mod) | Aggregation queries (KPI SQL from the design §6.1), campaign period totals |
| `docs/architecture/api-design.md` (mod) | Any field-name adjustments |

**Done by the end of this PR**
- The API answers the overview and campaign questions for seeded data, in the documented shapes.

**How to test**

| # | Command / action | Expected result |
| --- | --- | --- |
| 1 | `make test` | New unit and integration tests pass |
| 2 | `make seed-demo`, then `curl localhost:8000/api/v1/accounts` | Demo accounts with open-alert counts |
| 3 | `curl "localhost:8000/api/v1/accounts/<id>/kpis"` | 4 KPIs with `value_display`, `change_display`, `is_good` |
| 4 | `curl "localhost:8000/api/v1/campaigns/<id>/series?metric=cost&from=…&to=…"` | Points with baseline band; one point has an `anomaly` object |
| 5 | `curl -i localhost:8000/api/v1/accounts/00000000-0000-0000-0000-000000000000` | `404`, `application/problem+json`, `code: NOT_FOUND` |
| 6 | Open `/docs` | New endpoints documented with examples |

**Closes:** AC-20.1 (API part), AC-20.2, AC-20.3, AC-21.1 (data part).

---

### PR-12 — Alert and notification endpoints, OpenAPI export

| Milestone | Branch | Backlog | Stories / FRs | Depends on | Size |
| --- | --- | --- | --- | --- | --- |
| M3 | `api/alerts-endpoints` | AN-043, AN-044, AN-045 | US-22, US-23; FR-09, FR-14 | PR-11 | M |

**Goal.** Serve alert lists and details, and make the API contract a committed, checked artefact.

**Files added**

| File | Purpose |
| --- | --- |
| `backend/anometrics/api/schemas/alerts.py`, `notifications.py` (new) | List item, detail (anomalies, events, notifications with masked emails) |
| `backend/anometrics/api/routers/alerts.py` (new) | `GET /alerts` (filters: account, campaign, metric, severity, status, from/to, muted; sort; paging), `GET /alerts/{id}` |
| `backend/anometrics/api/routers/notifications.py` (new) | `GET /notifications`, `POST /notifications/{id}/read` |
| `backend/anometrics/services/alerts.py` (new) | Query building for list filters; detail assembly |
| `backend/scripts/export_openapi.py` (new) | Writes `openapi.json` deterministically (sorted keys) |
| `openapi/openapi.json` (new) | Committed contract |
| `backend/tests/integration/api/test_alerts_list_api.py` (new) | 60 alerts → 25 per page newest first (AC-22.1); severity+status filters (AC-22.2 API part); sort by severity order and tie-break (AC-22.3); `retracted` hidden by default |
| `backend/tests/integration/api/test_alert_detail_api.py` (new) | All anomaly fields present (AC-23.1 data); events; masked recipient |
| `backend/tests/integration/api/test_notifications_api.py` (new) | List unread; mark read |
| `backend/tests/unit/api/test_openapi_snapshot.py` (new) | Generated spec equals committed `openapi/openapi.json` |

**Files modified**

| File | Change |
| --- | --- |
| `backend/anometrics/main.py` (mod) | Register routers |
| `backend/anometrics/repositories/alerts.py` (mod) | Filtered list query (design §6.3), detail loader |
| `.github/workflows/ci.yml` (mod) | New job **contract**: validate `openapi/openapi.json` with `openapi-spec-validator`; fail if export differs from the committed file |
| `Makefile` (mod) | `api-client` target (backend half: export OpenAPI) |
| `docs/architecture/api-design.md` (mod) | Link to `openapi/openapi.json` |

**Done by the end of this PR**
- Alert list/detail and notifications are served; the API contract is versioned in Git and checked in CI.

**How to test**

| # | Command / action | Expected result |
| --- | --- | --- |
| 1 | `make test` | New tests pass |
| 2 | `curl "localhost:8000/api/v1/alerts?severity=critical&status=open&sort=severity"` | Only critical open alerts, critical first |
| 3 | `curl localhost:8000/api/v1/alerts/<id>` | Detail with anomalies (method, window, baseline, spread, z, ratio) |
| 4 | Change a response model field without re-exporting, run `make test-unit` | Snapshot test fails → run `make api-client` → passes |

**Closes:** AC-22.1, AC-22.3, AC-23.1 (API part); contract check for the frontend.

---
## M4 — MVP dashboard

### PR-13 — Angular shell, routing and generated API client

| Milestone | Branch | Backlog | Stories / FRs | Depends on | Size |
| --- | --- | --- | --- | --- | --- |
| M4 | `web/app-shell` | AN-051 | US-02 (UI) | PR-03, PR-12 | M |

**Goal.** A navigable application frame that talks to the API through a typed, generated client.

**Files added**

| File | Purpose |
| --- | --- |
| `frontend/scripts/generate-api.mjs` (new) | Runs `openapi-typescript` on `../openapi/openapi.json` → `src/app/core/api/schema.d.ts` |
| `frontend/src/app/core/api/schema.d.ts` (new, generated) | API types (committed; regenerated by `make api-client`) |
| `frontend/src/app/core/api/api-client.ts` (new) | Injectable typed wrapper around `HttpClient` for each endpoint (`getAccounts`, `getKpis`, `getSeries`, `getAlerts`, …) |
| `frontend/src/app/core/account-context.ts` (new) | Service holding `selectedAccountId` and `accounts` as signals; persists the selection in the URL query (`?account=`) |
| `frontend/src/app/core/error-interceptor.ts` (new) | Turns problem-details responses into toasts using `title`/`detail` |
| `frontend/src/app/core/toast-service.ts` (new) | Signal-based toast queue |
| `frontend/src/app/core/layout/app-shell.ts`, `.html`, `.css` (new) | Header (logo, account switcher, placeholder for unread badge and user menu), side navigation (Overview, Alerts, Settings, Jobs — later items hidden until their PRs), main outlet, skip-to-content link |
| `frontend/src/app/core/layout/account-switcher.ts`, `.html`, `.css` (new) | Accessible select listing accounts; "All accounts" option for lists |
| `frontend/src/app/shared/components/toast-host/toast-host.ts`, `.html`, `.css` (new) | `aria-live="polite"` region rendering toasts |
| `frontend/src/app/shared/components/empty-state/empty-state.ts`, `.html` (new) | Reusable "no data yet" block |
| `frontend/src/app/core/api/api-client.spec.ts` (new) | URL building and query params per method (HttpTestingController) |
| `frontend/src/app/core/account-context.spec.ts` (new) | Default selection = first account; URL sync |
| `frontend/src/app/core/error-interceptor.spec.ts` (new) | Problem details → toast text |
| `frontend/src/app/core/layout/app-shell.spec.ts` (new) | Renders nav; skip link focuses main |

**Files modified**

| File | Change |
| --- | --- |
| `frontend/src/app/app.routes.ts` (mod) | Shell route with lazy children: `overview` (placeholder), `alerts` (placeholder); default redirect to `overview` |
| `frontend/src/app/app.config.ts` (mod) | Register interceptors; `provideZonelessChangeDetection` if not default |
| `frontend/package.json` (mod) | Add `openapi-typescript` (dev); script `generate:api` |
| `Makefile` (mod) | `api-client` now also runs `npm run generate:api` |
| `.github/workflows/ci.yml` (mod) | **contract** job also regenerates `schema.d.ts` and fails on diff |

**Done by the end of this PR**
- The app has a header, navigation and account switcher populated from the API; errors show as accessible toasts.

**How to test**

| # | Command / action | Expected result |
| --- | --- | --- |
| 1 | `make lint && make test-unit` | New frontend specs pass |
| 2 | `make up && make seed-demo`, open `http://localhost:4200` | Shell renders; account switcher lists demo accounts; choosing one updates `?account=` in the URL |
| 3 | Stop the `api` container and reload | Toast: a readable error, not a stack trace |
| 4 | Keyboard: press Tab on load | First focus is "Skip to content" |
| 5 | Change a backend response model, run `make api-client` without committing, push | CI **contract** job fails until the generated file is committed |

**Closes:** AC-02.1 (UI listing of linked accounts, all accounts visible until auth in PR-17).

---

### PR-14 — Overview page: KPI cards and campaign table

| Milestone | Branch | Backlog | Stories / FRs | Depends on | Size |
| --- | --- | --- | --- | --- | --- |
| M4 | `web/overview` | AN-052 | US-20; FR-12 | PR-13 | M |

**Goal.** The first screen answers "how is this account doing?" in seconds.

**Files added**

| File | Purpose |
| --- | --- |
| `frontend/src/app/features/overview/overview-page.ts`, `.html`, `.css` (new) | Date-range selector (last 7 / 14 / 30 days), KPI card row, campaign table, latest alerts list |
| `frontend/src/app/features/overview/overview.routes.ts` (new) | Lazy route definition |
| `frontend/src/app/shared/components/kpi-card/kpi-card.ts`, `.html`, `.css` (new) | Label, value, change with arrow; colour from `is_good` **and** text ("up 51.9%, worse") for accessibility |
| `frontend/src/app/shared/components/severity-badge/severity-badge.ts`, `.html`, `.css` (new) | Text + icon (▲ critical, ● warning, ◆ info) |
| `frontend/src/app/features/overview/campaign-table.ts`, `.html`, `.css` (new) | Sortable table: name, status, spend, clicks, conversions, CPA, open alerts; row links to campaign page |
| `frontend/src/app/features/overview/latest-alerts.ts`, `.html` (new) | 5 most recent open alerts with severity badges |
| `frontend/src/app/shared/components/kpi-card/kpi-card.spec.ts` (new) | Renders "—" for null; up/down + good/bad text |
| `frontend/src/app/features/overview/overview-page.spec.ts` (new) | Calls KPI and campaign endpoints with the selected range; renders 4 cards |
| `frontend/src/app/features/overview/campaign-table.spec.ts` (new) | Sorting; empty state |

**Files modified**

| File | Change |
| --- | --- |
| `frontend/src/app/app.routes.ts` (mod) | `overview` route points to the real page |
| `frontend/src/styles.css` (mod) | Table and card tokens; focus styles |

**Done by the end of this PR**
- Overview shows KPI cards with period comparison, a campaign table and the latest alerts for the selected account.

**How to test**

| # | Command / action | Expected result |
| --- | --- | --- |
| 1 | `make test-unit` | New specs pass |
| 2 | Open Overview with the demo account | 4 KPI cards; values match `curl …/kpis` for the same range |
| 3 | Switch range to 14 days | Cards and table refresh; URL keeps `?range=14` |
| 4 | Pick an account/range with zero conversions | CPA card shows "—" |
| 5 | Keyboard-sort the campaign table by spend | Sort works with Enter/Space on the header; `aria-sort` updates |

**Closes:** AC-20.1 (UI), AC-20.2 (UI).

---

### PR-15 — Trend chart with baseline band

| Milestone | Branch | Backlog | Stories / FRs | Depends on | Size |
| --- | --- | --- | --- | --- | --- |
| M4 | `web/trend-chart` | AN-050 (OD3), AN-053 | US-21; FR-13; NFR-10 | PR-13 | L |

**Goal.** Show how unusual a day really is: values, the normal range and anomaly markers, with an accessible table alternative.

**Files added**

| File | Purpose |
| --- | --- |
| `frontend/src/app/shared/components/trend-chart/trend-chart.ts`, `.html`, `.css` (new) | Wrapper around the chosen chart library (OD3): line for values, line for baseline, shaded band, distinct markers (shape + colour) on anomaly days; gaps for missing days; markers keyboard-focusable and emit `anomalySelected(alertId)` |
| `frontend/src/app/shared/components/trend-chart/trend-chart-table.ts`, `.html` (new) | Same data as a table (date, value, usual, range, anomaly) |
| `frontend/src/app/shared/components/trend-chart/chart-adapter.ts` (new) | The only file that imports the chart library; maps `SeriesResponse` → library options |
| `frontend/src/app/features/campaign/campaign-page.ts`, `.html`, `.css` (new) | Campaign header, metric selector (8 metrics), date range, chart, "Show as table" toggle, "learning normal range (n of 7 days)" state |
| `frontend/src/app/features/campaign/campaign.routes.ts` (new) | `/campaigns/:id?metric=cost` |
| `frontend/src/app/shared/components/trend-chart/chart-adapter.spec.ts` (new) | Band computed from `band_low/high`; `null` baseline → no band; anomaly points flagged |
| `frontend/src/app/features/campaign/campaign-page.spec.ts` (new) | Metric switch updates URL and request; toggle shows table |

**Files modified**

| File | Change |
| --- | --- |
| `frontend/package.json` (mod) | Chart library dependency (per OD3) |
| `frontend/src/app/app.routes.ts` (mod) | Campaign route |
| `frontend/src/app/features/overview/campaign-table.html` (mod) | Row links to campaign page |
| `docs/planning/decision-log.md` (mod) | **Close OD3**: library chosen, criteria results, bundle-size impact |

**Done by the end of this PR**
- The campaign page shows the planted spike far above the shaded normal range; the table view carries the same information.

**How to test**

| # | Command / action | Expected result |
| --- | --- | --- |
| 1 | `make test-unit` | New specs pass |
| 2 | Open the demo campaign with the planted spend spike, metric "Spend" | Spike point marked, clearly above the band |
| 3 | Tab to the marker, press Enter | Emits selection (navigates to alert detail after PR-16; logs/announces before) |
| 4 | Click "Show as table" | Table with the same dates and values |
| 5 | `npm run build` | Initial bundle within budget; chart code in a lazy chunk |

**Closes:** AC-21.1 (UI), AC-21.3; part of AC-21.2 (completed in PR-16).

---

### PR-16 — Alert list, alert detail and notifications · tag v0.1.0

| Milestone | Branch | Backlog | Stories / FRs | Depends on | Size |
| --- | --- | --- | --- | --- | --- |
| M4 | `web/alerts` | AN-054, AN-055 | US-22, US-23; FR-14, FR-10 (in-app UI) | PR-14, PR-15 | L |

**Goal.** Complete the MVP: triage alerts in a list, understand one in detail, and see in-app notifications. First end-to-end tests.

**Files added**

| File | Purpose |
| --- | --- |
| `frontend/src/app/features/alerts/alerts.routes.ts` (new) | `/alerts`, `/alerts/:id` |
| `frontend/src/app/features/alerts/alert-list-page.ts`, `.html`, `.css` (new) | Filters (account incl. "All", campaign, metric, severity, status, dates), sort, pagination; filters stored in URL |
| `frontend/src/app/features/alerts/alert-filters.ts`, `.html` (new) | Filter form (accessible labels) |
| `frontend/src/app/features/alerts/alert-detail-page.ts`, `.html`, `.css` (new) | Headline, what-to-check (placeholder text until PR-20), anomaly table, trend chart for headline metric, events, delivery status |
| `frontend/src/app/core/layout/notifications-panel.ts`, `.html`, `.css` (new) | Header dropdown listing recent in-app notifications; opening one navigates and marks read |
| `frontend/src/app/features/alerts/alert-list-page.spec.ts` (new) | Filters → query params; pagination |
| `frontend/src/app/features/alerts/alert-detail-page.spec.ts` (new) | Renders all anomaly fields |
| `frontend/e2e/playwright.config.ts` (new) | Base URL, Chromium only for now, traces on failure |
| `frontend/e2e/support/seed.ts` (new) | Calls `docker compose exec api anometrics demo seed --manifest data/manifests/synthetic_mini.yaml --fixture e2e` before the suite |
| `frontend/e2e/tests/mvp-journeys.spec.ts` (new) | E2E-02 (spike on chart → marker opens detail) and E2E-03 (filters + sort + URL) with axe checks |
| `.github/workflows/e2e.yml` (new) | On PRs to `main` and nightly: compose up, seed, Playwright, upload report |

**Files modified**

| File | Change |
| --- | --- |
| `frontend/src/app/core/layout/app-shell.html` (mod) | Show Alerts nav and notifications panel |
| `frontend/src/app/shared/components/trend-chart/trend-chart.ts` (mod) | Marker selection navigates to `/alerts/:id` |
| `frontend/package.json` (mod) | `@playwright/test`, `@axe-core/playwright` |
| `Makefile` (mod) | `e2e` target |
| `CHANGELOG.md` (mod) | Release section **0.1.0 — MVP** |
| `README.md` (mod) | MVP screenshot (synthetic data), "Try it locally" steps |

**Done by the end of this PR**
- **MVP:** on a fresh clone, `make up && make migrate && make seed-demo` shows a planted spike as an alert on the dashboard, the chart and the alert detail.
- Tag `v0.1.0` and a GitHub Release with a short demo recording.

**How to test**

| # | Command / action | Expected result |
| --- | --- | --- |
| 1 | `make test` | All unit and integration tests pass |
| 2 | `make e2e` | E2E-02 and E2E-03 pass; axe reports no serious/critical issues |
| 3 | Manual: Alerts → filter Critical + Open → sort by severity → copy URL into a new tab | Same filtered view |
| 4 | Manual: open a notification from the header | Alert detail opens; unread state clears in the panel |
| 5 | Fresh-clone check on another folder | MVP works with the 3 commands above |

**Closes:** AC-21.2, AC-22.1 (UI), AC-22.2, AC-22.3 (UI), AC-23.1; milestone **M4 exit**.

---

## M5 — Product completeness

### PR-17 — Login, tokens, scope checks and cross-account tests

| Milestone | Branch | Backlog | Stories / FRs | Depends on | Size |
| --- | --- | --- | --- | --- | --- |
| M5 | `auth/login-and-scope` | AN-060 – AN-064 | US-01 – US-03; FR-15; NFR-03, NFR-04 | PR-16 | L |

**Goal.** Only authenticated users see data, and only for accounts linked to them — proven for every route.

**Files added**

| File | Purpose |
| --- | --- |
| `backend/anometrics/core/security.py` (new) | argon2id hash/verify; JWT encode/decode (HS256, 15 min, `sub`, `jti`, `adm`); random refresh token + SHA-256 hashing |
| `backend/anometrics/repositories/users.py` (new) | Users, user-account links, refresh tokens (create, rotate, revoke family), login attempts |
| `backend/anometrics/services/auth.py` (new) | `login` (same error for unknown email / wrong password; lockout after 5 in 10 min), `refresh` (rotation; reuse → revoke family), `logout` |
| `backend/anometrics/api/schemas/auth.py` (new) | Login request/response, `Me` |
| `backend/anometrics/api/routers/auth.py` (new) | `POST /auth/login`, `/auth/refresh`, `/auth/logout` (cookie `am_refresh`, `X-Requested-With` check) |
| `backend/anometrics/api/routers/me.py` (new) | `GET /me` |
| `backend/tests/unit/core/test_security.py` (new) | Hash/verify; token expiry; tampered token rejected |
| `backend/tests/integration/api/test_auth_login.py` (new) | AC-01.1 (cookie flags), AC-01.2 (identical messages), AC-01.4 (401 without token) |
| `backend/tests/integration/api/test_auth_lockout.py` (new) | AC-01.3 |
| `backend/tests/integration/api/test_auth_refresh.py` (new) | AC-03.1 (expired → 401 → refresh works), rotation, reuse revokes family, AC-03.3 (7-day expiry) |
| `backend/tests/integration/api/test_auth_logout.py` (new) | AC-03.2 |
| `backend/tests/integration/api/test_cross_account.py` (new) | Enumerates every route with an account/campaign/alert/settings ID from the app's route table; user A → user B's resources → 404 for each (AC-02.3, NFR-04) |
| `backend/tests/unit/api/test_route_scope_dependency.py` (new) | Every non-public route depends on `get_scope`; fails when a new route forgets it |
| `frontend/src/app/core/auth/auth-session.ts` (new) | Signal-based session: access token in memory, current user, `login`, `logout`, `refresh` |
| `frontend/src/app/core/auth/auth-interceptor.ts` (new) | Adds bearer token; on `401 TOKEN_EXPIRED` refreshes once and retries; on failure → login page |
| `frontend/src/app/core/auth/auth-guard.ts` (new) | Protects shell routes; tries a silent refresh on first load |
| `frontend/src/app/features/login/login-page.ts`, `.html`, `.css` (new) | Email/password form, error and lockout messages, accessible labels |
| `frontend/src/app/core/auth/auth-interceptor.spec.ts`, `auth-guard.spec.ts` (new) | Refresh-and-retry once; redirect on failure |
| `frontend/src/app/features/login/login-page.spec.ts` (new) | Validation and error display |
| `frontend/e2e/tests/auth.spec.ts` (new) | E2E-01, E2E-09, E2E-10, E2E-11 |

**Files modified**

| File | Change |
| --- | --- |
| `backend/anometrics/api/deps.py` (mod) | Replace temporary scope with `get_current_user` + `get_scope` (linked account IDs); `require_admin` |
| `backend/anometrics/api/routers/*.py` (mod) | Every data router takes `scope` and passes it to services |
| `backend/anometrics/services/dashboard.py`, `services/alerts.py` (mod) | All queries filtered by scope; out-of-scope → `NotFound` |
| `backend/anometrics/cli.py` (mod) | `anometrics users add EMAIL [--admin]` (password prompt), `users link EMAIL ACCOUNT_ID` |
| `backend/anometrics/demo.py` (mod) | Seeds users meera, arjun, sana, admin (password from `DEMO_PASSWORD`) with the links from the acceptance fixtures |
| `backend/anometrics/core/config.py` (mod) | `jwt_signing_key`, token lifetimes, cookie `secure` flag (false only when `env=local`) |
| `backend/anometrics/main.py` (mod) | CORS with credentials for the frontend origin |
| `frontend/src/app/app.routes.ts` (mod) | `/login` route; guard on shell |
| `frontend/src/app/core/layout/app-shell.html` (mod) | User menu with Log out |
| `.env.example` (mod) | `JWT_SIGNING_KEY`, `DEMO_PASSWORD` |
| `docs/architecture/api-design.md` (mod) | Confirm cookie name/path and headers |

**Done by the end of this PR**
- Login, silent refresh and logout work; lockout works; every route is scoped and proven so.

**How to test**

| # | Command / action | Expected result |
| --- | --- | --- |
| 1 | `make test` | All auth and cross-account tests pass |
| 2 | `make e2e` | Auth journeys pass |
| 3 | Manual: log in as Meera; open DevTools → Application → Cookies | `am_refresh` is `HttpOnly`, `SameSite=Strict`, path `/api/v1/auth` |
| 4 | Manual: copy one of Arjun's alert URLs into Meera's session | "Not found" page |
| 5 | Manual: 6 wrong passwords | Lockout message, then login works after 10 minutes (or after clearing attempts in a test DB) |

**Closes:** AC-01.1 – AC-01.4, AC-02.1 – AC-02.3, AC-03.1 – AC-03.3; NFR-04.

---

### PR-18 — Alert status workflow, mutes and unread count

| Milestone | Branch | Backlog | Stories / FRs | Depends on | Size |
| --- | --- | --- | --- | --- | --- |
| M5 | `alerts/workflow` | AN-065, AN-066, AN-067 | US-17, US-18, US-19; FR-11, FR-21, FR-24 | PR-17 | M |

**Goal.** Users can act on alerts, silence planned changes and see what is unread.

**Files added**

| File | Purpose |
| --- | --- |
| `backend/anometrics/alerts/workflow.py` (new) | Pure state machine: allowed transitions; `InvalidStatusTransition` |
| `backend/anometrics/repositories/mutes.py` (new) | Create, end, `is_muted(campaign_id, at)` |
| `backend/anometrics/api/schemas/mutes.py` (new) | Mute request/response (`days` ∈ 1, 3, 7, 14) |
| `backend/tests/unit/alerts/test_workflow.py` (new) | Every allowed and disallowed pair (AC-17.2) |
| `backend/tests/integration/api/test_alert_status_api.py` (new) | PATCH with note stores user/time/note + event (AC-17.1); 409 on invalid; bulk endpoint partial results |
| `backend/tests/integration/jobs/test_mute_notifications.py` (new) | Muted → alert stored with `is_muted`, notification `skipped_muted` (AC-18.1); after expiry → notifies (AC-18.2) |
| `backend/tests/integration/api/test_unread_count_api.py` (new) | Count and mark-read |
| `frontend/src/app/features/alerts/alert-status-actions.ts`, `.html` (new) | Acknowledge / Dismiss / False positive buttons with optional note dialog |
| `frontend/src/app/features/alerts/mute-dialog.ts`, `.html` (new) | Choose 1/3/7/14 days and reason |
| `frontend/src/app/features/alerts/alert-events.ts`, `.html` (new) | Event timeline |
| `frontend/src/app/core/layout/unread-badge.ts`, `.html` (new) | Polls `/notifications/unread-count` every 60 s; `aria-label="3 unread alerts"` |
| `frontend/src/app/features/alerts/alert-status-actions.spec.ts`, `frontend/src/app/core/layout/unread-badge.spec.ts` (new) | UI behaviour |
| `frontend/e2e/tests/alert-workflow.spec.ts` (new) | E2E-04, E2E-05, E2E-08 |

**Files modified**

| File | Change |
| --- | --- |
| `backend/anometrics/api/routers/alerts.py` (mod) | `PATCH /alerts/{id}`, `POST /alerts/bulk-status` |
| `backend/anometrics/api/routers/campaigns.py` (mod) | `POST /campaigns/{id}/mutes`, `DELETE /campaigns/{id}/mutes/{mute_id}` |
| `backend/anometrics/api/routers/notifications.py` (mod) | `GET /notifications/unread-count` |
| `backend/anometrics/services/alerts.py` (mod) | Status changes + events; bulk |
| `backend/anometrics/jobs/notify.py` (mod) | Skip when muted (`skipped_muted`) |
| `frontend/src/app/features/alerts/alert-list-page.html` (mod) | Bulk acknowledge; muted label |
| `frontend/src/app/features/alerts/alert-detail-page.html` (mod) | Actions, events, mute button |
| `frontend/src/app/core/layout/app-shell.html` (mod) | Unread badge |
| `openapi/openapi.json`, `frontend/src/app/core/api/schema.d.ts` (mod) | Regenerated |

**Done by the end of this PR**
- Alerts can be acknowledged, dismissed or marked false positive with notes and history; campaigns can be muted; the unread badge works.

**How to test**

| # | Command / action | Expected result |
| --- | --- | --- |
| 1 | `make test && make e2e` | New tests pass |
| 2 | Manual: acknowledge an alert with a note | Status badge and event timeline update; list shows "Acknowledged" |
| 3 | Manual: try to reopen a dismissed alert via API (`PATCH` to `open`) | 409 `INVALID_STATUS_TRANSITION` |
| 4 | Manual: mute a campaign for 3 days, run `anometrics pipeline --as-of` on a day with a planted anomaly for it | Alert shows "Muted until …"; no new notification |

**Closes:** AC-17.1, AC-17.2, AC-18.1, AC-18.2, AC-19.1. (AC-17.3 is closed in PR-25.)

---

### PR-19 — Settings API and page, change history

| Milestone | Branch | Backlog | Stories / FRs | Depends on | Size |
| --- | --- | --- | --- | --- | --- |
| M5 | `settings/detection-and-channels` | AN-068 | US-13, US-24; FR-16 | PR-17 | M |

**Goal.** Analysts can tune detection and choose alert channels per account, with every change recorded.

**Files added**

| File | Purpose |
| --- | --- |
| `backend/anometrics/api/schemas/settings.py` (new) | Nested settings model with ranges (window 7–56, threshold 2.0–5.0, lag 0–7, etc.), email list validation |
| `backend/anometrics/api/routers/settings.py` (new) | `GET/PUT /accounts/{id}/settings`, `GET /accounts/{id}/settings/history` |
| `backend/anometrics/services/settings.py` (new) | Validate cross-field rules (`min_history_days ≤ window_days`); diff old/new; write `settings_history` rows |
| `backend/tests/unit/api/test_settings_schema.py` (new) | Threshold 9 → "Threshold must be between 2.0 and 5.0" (AC-13.2); bad email (AC-24.2) |
| `backend/tests/integration/api/test_settings_api.py` (new) | PUT then GET round trip; history rows with old/new/user/time (AC-13.3) |
| `backend/tests/integration/jobs/test_settings_applied.py` (new) | After switching to `mad`/28/3.5, next detect run stores anomalies with those values (AC-13.1); email off → in-app only (AC-24.1) |
| `frontend/src/app/features/settings/settings-page.ts`, `.html`, `.css` (new) | Sections: Detection (method, window, threshold, history), Volume rules, Zero-conversion rule, Channels (in-app, email, minimum severity, recipients), Change history |
| `frontend/src/app/features/settings/settings.routes.ts` (new) | `/settings` |
| `frontend/src/app/features/settings/settings-page.spec.ts` (new) | Field errors shown from 422 field paths |
| `frontend/e2e/tests/settings.spec.ts` (new) | E2E-06 |

**Files modified**

| File | Change |
| --- | --- |
| `backend/anometrics/repositories/settings.py` (mod) | Update + history writes |
| `backend/anometrics/jobs/notify.py` (mod) | Respect `in_app_enabled`, `email_enabled`, `email_min_severity` |
| `frontend/src/app/app.routes.ts`, `core/layout/app-shell.html` (mod) | Settings route and nav item |
| `openapi/openapi.json`, `frontend/src/app/core/api/schema.d.ts` (mod) | Regenerated |

**Done by the end of this PR**
- Settings can be viewed, validated, saved and audited; detection and notification read them on the next run.

**How to test**

| # | Command / action | Expected result |
| --- | --- | --- |
| 1 | `make test && make e2e` | New tests pass |
| 2 | Manual: set threshold to 9 | Inline error; Save disabled or rejected with the field message |
| 3 | Manual: switch to MAD / 28 / 3.5, save, run `anometrics detect` | New anomalies show method `mad`, 28-day window in alert detail |
| 4 | Manual: open Change history | One row per changed field with your email and time |

**Closes:** AC-13.1 – AC-13.3, AC-24.1, AC-24.2.

---

### PR-20 — Alert templates, email delivery and golden tests

| Milestone | Branch | Backlog | Stories / FRs | Depends on | Size |
| --- | --- | --- | --- | --- | --- |
| M5 | `notify/email` | AN-069 (OD2), AN-070, AN-071 | US-15, US-16; FR-10, FR-19; NFR-05 | PR-18, PR-19 | L |

**Goal.** Every alert reads exactly as specified in the [alert message spec](../detection/alert-message-spec.md), and arrives by email when enabled.

**Files added**

| File | Purpose |
| --- | --- |
| `backend/anometrics/alerts/templates/context.py` (new) | `RenderContext` dataclass (account, campaign, anomalies, settings, links) |
| `backend/anometrics/alerts/templates/phrases.py` (new) | Multiple-vs-percentage rule, window words (`zscore`/`mad`), metric words |
| `backend/anometrics/alerts/templates/hints.py` (new) | "What to check" library (spec §7) |
| `backend/anometrics/alerts/templates/details.py` (new) | Details line (window dates, baseline, variation, z, threshold, method) |
| `backend/anometrics/alerts/templates/subjects.py` (new) | Email subject rules (spec §8.1), truncation to 60 chars |
| `backend/anometrics/alerts/templates/render.py` (new) | `render_alert(ctx) -> RenderedAlert` (headline, what_to_check, other_lines, details, subject, text, html); persistent-change suffix; retracted/update variants |
| `backend/anometrics/alerts/templates/email.txt.j2`, `email.html.j2` (new) | Email layouts (single column, ≤ 600 px, text + icon severity, `lang="en"`, autoescape) |
| `backend/anometrics/alerts/mailer.py` (new) | `Mailer` protocol; `SmtpMailer` (local mailpit / SMTP provider) and, if OD2 chooses an HTTP API, `ApiMailer`; `InMemoryMailer` for tests; retry 3× (2 s, 4 s, 8 s) with injected sleeper |
| `backend/tests/golden/alerts/*.txt` (new) | One golden file per metric × direction × severity, zero-conversion, grouped, persistent, retracted, update |
| `backend/tests/unit/alerts/test_headlines_golden.py` (new) | Renders each case and compares to its golden file (`--update-golden` flag to rewrite) |
| `backend/tests/unit/alerts/test_render_completeness.py` (new) | Every rendered alert contains campaign, metric words, observed, usual, window, date, severity, what-to-check (NFR-05) |
| `backend/tests/unit/alerts/test_subjects.py` (new) | AC-15.1 subject `[Critical] Campaign X: spend 3.2× normal` |
| `backend/tests/unit/alerts/test_escaping.py` (new) | Campaign named `<script>…` escaped in HTML |
| `backend/tests/unit/alerts/test_lengths.py` (new) | Headlines ≤ 160 chars for names ≤ 40 chars |
| `backend/tests/integration/jobs/test_email_notifications.py` (new) | AC-15.1/15.2 content via `InMemoryMailer`; info alert → no email (AC-15.4); severity increase → "Update:" email, plain addition → none (AC-16.2) |
| `backend/tests/integration/jobs/test_email_failure.py` (new) | 3 failures → notification `failed`, in-app exists, detail shows "Email not delivered" (AC-15.3) |
| `frontend/e2e/tests/email.spec.ts` (new) | E2E-15: reads mailpit's HTTP API; subject and link correct; link opens alert |

**Files modified**

| File | Change |
| --- | --- |
| `backend/anometrics/alerts/templates/headlines.py` (mod) | Replaced by full renderer (kept as thin re-export) |
| `backend/anometrics/jobs/notify.py` (mod) | Email notifications per recipient (unique key), retries, statuses |
| `backend/anometrics/jobs/detect.py` (mod) | Store rendered `headline` and `what_to_check` on alerts using `render_alert` |
| `backend/anometrics/core/config.py`, `.env.example` (mod) | Mail settings (`MAIL_HOST`, `MAIL_PORT`, `MAIL_FROM`, `MAIL_API_KEY` if API) |
| `backend/pyproject.toml` (mod) | Add `jinja2` |
| `frontend/src/app/features/alerts/alert-detail-page.html` (mod) | Real what-to-check text; delivery status per channel |
| `docs/planning/decision-log.md` (mod) | **Close OD2** (provider chosen and why) |
| `docs/detection/alert-message-spec.md` (mod) | Link golden folder; note any wording changed after review |

**Done by the end of this PR**
- Alerts read exactly as specified; emails arrive in mailpit locally with correct subject, body and links; failures are visible.

**How to test**

| # | Command / action | Expected result |
| --- | --- | --- |
| 1 | `make test` | Golden, completeness, escaping and email tests pass |
| 2 | `make seed-demo`, open `http://localhost:8025` | Emails for warning/critical alerts; subjects as in the spec |
| 3 | Open one email on a phone-width window | Headline first; readable without images |
| 4 | Stop mailpit, run the pipeline on a new anomaly day | Notification `failed` after 3 attempts; in-app still appears; detail shows "Email not delivered" |
| 5 | `make e2e` | E2E-15 passes |

**Closes:** AC-15.1 – AC-15.4, AC-16.2 (email part); NFR-05; milestone **M5 exit**.

---
## M6 — Google Ads and operations

### PR-21 — Google Ads API adapter with retries and fakes

| Milestone | Branch | Backlog | Stories / FRs | Depends on | Size |
| --- | --- | --- | --- | --- | --- |
| M6 | `sources/google-ads` | AN-080 – AN-084 | US-04, US-05; FR-01 – FR-03, FR-23 | PR-06 | M |

**Goal.** Read account metadata, campaigns and daily metrics from the Google Ads API safely, with every failure mode handled and tested without calling Google in CI.

**Files added**

| File | Purpose |
| --- | --- |
| `backend/anometrics/sources/gaql.py` (new) | The three GAQL queries from [google-ads-integration §5](../data/google-ads-integration.md#5-queries-gaql); dates inserted only from `date` objects |
| `backend/anometrics/sources/backoff.py` (new) | `BackoffPolicy` (base 2 s, ×2, max attempts, ±25% jitter, honours `retry_delay`, injected sleeper and RNG) |
| `backend/anometrics/sources/google_ads_errors.py` (new) | `classify(exc) -> Retry | StopAccount(code) | StopRun(code)` mapping quota, auth, authorization, query, transient and version errors to the codes in the integration doc; extracts Google `request_id` for logs |
| `backend/anometrics/sources/google_ads.py` (new) | `GoogleAdsSource` implementing `SourceAdapter`: client from environment with pinned API version, **no developer token**; metadata (rejects manager accounts), campaigns, daily metrics via SearchStream (materialised per attempt); field mapping incl. conversions → `Decimal`, value → micros |
| `backend/tests/fakes/fake_google_ads.py` (new) | `FakeGoogleAdsService` with scripted batches: normal rows, empty result, failure mid-stream, `RESOURCE_TEMPORARILY_EXHAUSTED` ×2 then success, `RESOURCE_EXHAUSTED`, auth error, authorization error, query error |
| `backend/tests/fixtures/google_ads/customer.json`, `campaigns.json`, `metrics_3days.json` (new) | Recorded/hand-built shapes matching the pinned API version |
| `backend/tests/unit/sources/test_gaql.py` (new) | Query text for a date range; no string injection possible |
| `backend/tests/unit/sources/test_google_ads_mapping.py` (new) | Every row in the field-mapping table, incl. micros rounding |
| `backend/tests/unit/sources/test_backoff.py` (new) | Delay schedule with jitter bounds; `retry_delay` respected; gives up after 5 |
| `backend/tests/unit/sources/test_google_ads_errors.py` (new) | Each error class → expected decision and code |
| `backend/tests/integration/jobs/test_ingest_google_ads.py` (new) | Ingest with the fake: rows stored (AC-05.1); 429 ×2 then success (AC-05.2); quota → account `partial` + others continue (AC-05.3); auth → `AUTH_FAILED` with no secret in logs (AC-04.2); mid-stream failure → whole query retried, no duplicates |
| `backend/tests/unit/sources/test_search_paging.py` (new) | Metadata Search across >1 page reads all rows (AC-05.4) |

**Files modified**

| File | Change |
| --- | --- |
| `backend/pyproject.toml` (mod) | Add `google-ads` (version supporting the pinned API version), pinned in `uv.lock` |
| `backend/anometrics/core/config.py` (mod) | `google_ads_api_version`, `google_ads_max_retries`; credentials read by the library from `GOOGLE_ADS_*` env vars |
| `backend/anometrics/cli.py` (mod) | `anometrics accounts add --google-ads CUSTOMER_ID` (reads metadata, creates account + default settings) → AC-04.1; `ACCOUNT_NOT_ACCESSIBLE` on failure → AC-04.3; `anometrics ingest --source google_ads` |
| `backend/anometrics/jobs/pipeline.py` (mod) | Builds the adapter per account `source` |
| `.env.example` (mod) | `GOOGLE_ADS_CLIENT_ID`, `GOOGLE_ADS_CLIENT_SECRET`, `GOOGLE_ADS_REFRESH_TOKEN`, `GOOGLE_ADS_LOGIN_CUSTOMER_ID`, `GOOGLE_ADS_USE_PROTO_PLUS`, `ANOMETRICS_GOOGLE_ADS_API_VERSION` |
| `docs/data/google-ads-integration.md` (mod) | Update "checked on" date, library version, any API detail found during implementation |

**Done by the end of this PR**
- A real Google Ads test account can be added and ingested; all failure modes behave as designed and are tested offline.

**How to test**

| # | Command / action | Expected result |
| --- | --- | --- |
| 1 | `make test` | All new unit and integration tests pass; no network calls (CI has no Google credentials) |
| 2 | Manual smoke (local, with real `.env`): `anometrics accounts add --google-ads <test_client_id>` | Account created with name, currency, time zone |
| 3 | `anometrics ingest --source google_ads --account <id>` | `succeeded`, campaigns synced, **0 metric rows** (expected for test accounts), nothing gap-filled |
| 4 | Set `GOOGLE_ADS_REFRESH_TOKEN=invalid` and repeat 3 | `failed`, `AUTH_FAILED`, readable message; token value not in logs (`grep` the output) |
| 5 | Record smoke result (date, API version, library version) in the PR description | — |

**Closes:** AC-04.1 – AC-04.3, AC-05.1 – AC-05.4 (Google Ads path).

---

### PR-22 — Job status page, stale-data banner and backfill

| Milestone | Branch | Backlog | Stories / FRs | Depends on | Size |
| --- | --- | --- | --- | --- | --- |
| M6 | `ops/status-and-backfill` | AN-085, AN-086 | US-09, US-25, US-26; FR-20, FR-22 | PR-17, PR-21 | M |

**Goal.** Operators can see whether data is fresh and repair it safely.

**Files added**

| File | Purpose |
| --- | --- |
| `backend/anometrics/jobs/backfill.py` (new) | Ingest range → re-score each date in order (so flagged-day exclusion builds up correctly) → optional notify; `--dry-run` runs inside a rolled-back transaction and prints a diff (rows changed, anomalies created/retracted) |
| `backend/anometrics/jobs/runner.py` (new) | `JobRunner` protocol; `LocalRunner` (FastAPI background task) — `CloudRunJobRunner` added in PR-23 |
| `backend/anometrics/services/status.py` (new) | Stale-data rule: latest run failed, or no success in 26 h → banner text |
| `backend/anometrics/api/schemas/jobs.py` (new) | Job run list/detail, status, backfill request |
| `backend/anometrics/api/routers/job_runs.py` (new) | `GET /job-runs`, `GET /job-runs/{id}` |
| `backend/anometrics/api/routers/status.py` (new) | `GET /status` |
| `backend/anometrics/api/routers/admin.py` (new) | `POST /admin/jobs/pipeline`, `POST /admin/jobs/backfill` (admin only; 409 if lock held) |
| `backend/tests/integration/jobs/test_backfill.py` (new) | Dry run writes nothing and prints changes (AC-26.1); real run equals day-by-day replay result |
| `backend/tests/integration/jobs/test_concurrent_detect.py` (new) | Second detect on the same account exits with the documented message (AC-26.2) |
| `backend/tests/integration/api/test_status_api.py` (new) | Failed latest run → banner (AC-25.1 data); no success in 26 h → banner (AC-25.2) |
| `backend/tests/integration/api/test_admin_api.py` (new) | Non-admin → 403; admin → 202 with run ID; lock held → 409 |
| `frontend/src/app/features/jobs/jobs-page.ts`, `.html`, `.css` (new) | Last 30 runs: type, trigger, status, duration, counts, error; expandable child runs |
| `frontend/src/app/features/jobs/jobs.routes.ts` (new) | `/jobs` |
| `frontend/src/app/shared/components/stale-banner/stale-banner.ts`, `.html`, `.css` (new) | Banner on every page when `/status.data_stale`; links to Jobs page; `role="status"` |
| `frontend/src/app/features/jobs/jobs-page.spec.ts`, `stale-banner.spec.ts` (new) | Rendering |
| `frontend/e2e/tests/status.spec.ts` (new) | E2E-07 using the `failed_run` fixture |

**Files modified**

| File | Change |
| --- | --- |
| `backend/anometrics/cli.py` (mod) | `anometrics backfill --account ID --from D --to D [--dry-run] [--notify]` |
| `backend/anometrics/main.py` (mod) | Register routers |
| `backend/anometrics/demo.py` (mod) | `--fixture e2e` can add a `failed_run` |
| `frontend/src/app/core/layout/app-shell.html` (mod) | Stale banner + Jobs nav item |
| `openapi/openapi.json`, `frontend/src/app/core/api/schema.d.ts` (mod) | Regenerated |

**Done by the end of this PR**
- Jobs page and banner show data freshness; backfill (with dry run) repairs history safely.

**How to test**

| # | Command / action | Expected result |
| --- | --- | --- |
| 1 | `make test && make e2e` | New tests pass |
| 2 | `anometrics backfill --account <id> --from 2026-02-01 --to 2026-02-28 --dry-run` | Prints planned changes; tables unchanged afterwards |
| 3 | Insert a failed pipeline run (or run with a broken manifest path), reload the app | Banner "Data may be out of date: last update failed at …" |
| 4 | Log in as a non-admin and `POST /admin/jobs/pipeline` | 403 |

**Closes:** AC-25.1, AC-25.2, AC-26.1, AC-26.2; milestone **M6 exit**.

---

## M7 — Cloud

### PR-23 — Production images, Cloud Run, Scheduler and deploy workflow

| Milestone | Branch | Backlog | Stories / FRs | Depends on | Size |
| --- | --- | --- | --- | --- | --- |
| M7 | `deploy/cloud-run` | AN-090 (OD1, OD4), AN-091 – AN-094 | NFR-03, NFR-08, NFR-13 | PR-22 | L |

**Goal.** Anometrics runs in Google Cloud by itself every morning, deployed from GitHub without long-lived keys.

**Files added**

| File | Purpose |
| --- | --- |
| `deploy/nginx.conf` (new) | Serves the Angular build; SPA fallback; security headers (CSP allowing only self + API origin, HSTS, `X-Content-Type-Options`, `Referrer-Policy`, `frame-ancestors 'none'`); gzip |
| `deploy/cloudrun/api.service.yaml` (new) | Cloud Run service: image placeholder, min 0 / max 2, 512 MiB, concurrency 40, env from Secret Manager, service account `sa-api` |
| `deploy/cloudrun/web.service.yaml` (new) | nginx service (if OD4 = Cloud Run) |
| `deploy/cloudrun/pipeline.job.yaml` (new) | Cloud Run job: command `anometrics pipeline`, tasks 1, max retries 1, timeout 30 min, `sa-pipeline` |
| `deploy/cloudrun/migrate.job.yaml` (new) | Cloud Run job running `alembic upgrade head` with the migrator role |
| `deploy/scripts/bootstrap-gcp.sh` (new) | One-time, idempotent: enable APIs, Artifact Registry repo, service accounts and least-privilege roles, Workload Identity Federation pool/provider bound to this repository, empty secrets, billing budget alert placeholder |
| `deploy/scripts/scheduler.sh` (new) | Creates/updates the Cloud Scheduler job `30 6 * * *` Asia/Kolkata calling the Cloud Run Admin API to run the pipeline job as `sa-scheduler` |
| `deploy/README.md` (new) | Order of operations; what each script does; how to roll back |
| `.github/workflows/deploy.yml` (new) | On push to `main` after CI success (and manual dispatch): auth via WIF → build and push both images tagged with the git SHA → run migrate job and wait → deploy API and web → update pipeline job image → smoke `GET /api/v1/ready` |
| `backend/anometrics/jobs/runner_cloud.py` (new) | `CloudRunJobRunner` for admin endpoints (runs the pipeline job with argument overrides) |
| `docs/deployment/deployment-guide.md` (new) | Step-by-step first deploy and routine deploys |
| `docs/deployment/configuration.md` (new) | Every environment variable: purpose, default, secret or not, where set |
| `docs/deployment/cost-and-quotas.md` (new) | OD1 cost check numbers (with date checked), scale-to-zero settings, Google Ads operation budget |

**Files modified**

| File | Change |
| --- | --- |
| `backend/Dockerfile` (mod) | Multi-stage: `builder` (uv sync --frozen --no-dev) → `runtime` (slim, non-root user, `PORT` env, `uvicorn` entry for API; same image used for jobs via command override) |
| `frontend/Dockerfile` (mod) | `build` stage (`ng build --configuration production`) → `runtime` nginx stage with `deploy/nginx.conf` |
| `backend/anometrics/core/config.py` (mod) | `env=cloud` requires secrets present at start-up; cookies `Secure`; CORS origin from `APP_BASE_URL` |
| `backend/anometrics/api/routers/admin.py` (mod) | Picks `CloudRunJobRunner` when `env=cloud` |
| `backend/anometrics/api/routers/health.py` (mod) | `/ready` checks the database |
| `.github/workflows/ci.yml` (mod) | Build production images (no push) on PRs |
| `docs/planning/decision-log.md` (mod) | **Close OD1** (database host) and **OD4** (frontend hosting) |
| `README.md` (mod) | Live demo URL placeholder; architecture diagram |

**Done by the end of this PR**
- Merging to `main` deploys new images, runs migrations first, and updates the scheduled job.
- The pipeline runs at 06:30 IST daily on the cloud deployment.

**How to test**

| # | Command / action | Expected result |
| --- | --- | --- |
| 1 | `make test` and image builds in CI | Green; production images build |
| 2 | Run `deploy/scripts/bootstrap-gcp.sh` twice | Second run makes no changes (idempotent) |
| 3 | Merge to `main` | Deploy workflow: build → migrate → deploy → smoke all green; no JSON key used anywhere |
| 4 | `curl -i https://<api-url>/api/v1/ready` | `200` |
| 5 | Open the web URL and check response headers | CSP, HSTS, `nosniff`, `Referrer-Policy` present |
| 6 | Manually trigger the Scheduler job | A `pipeline` run appears on the Jobs page as `succeeded` |
| 7 | Wait for three scheduled mornings | Three consecutive `succeeded` runs (M7 exit criterion) |

**Closes:** NFR-03 (deployment controls), NFR-08 (same images locally and in cloud), AC-05.1 (scheduled trigger in cloud).

---

### PR-24 — Failure alerts, retention, budget and live demo data

| Milestone | Branch | Backlog | Stories / FRs | Depends on | Size |
| --- | --- | --- | --- | --- | --- |
| M7 | `ops/observability-retention` | AN-095, AN-096, AN-097 | NFR-09, NFR-12, NFR-13 | PR-23 | M |

**Goal.** The deployment tells the operator when it breaks, cleans up after itself, stays within budget and always shows fresh demo data.

**Files added**

| File | Purpose |
| --- | --- |
| `backend/anometrics/jobs/retention.py` (new) | Weekly step: metrics > 400 days, alerts > 2 years (cascade), job runs > 90 days, login attempts > 30 days, expired refresh tokens > 30 days |
| `data/manifests/demo_live.yaml` (new) | Rolling synthetic dataset: `date_range: { rolling_days: 120, end: yesterday }`, seed derived from the date so each day's data is stable once generated |
| `deploy/scripts/monitoring.sh` (new) | Log-based metric on `event="pipeline_finished" AND status!="succeeded"` + alert policy emailing the operator; uptime check on `/api/v1/ready` |
| `deploy/scripts/budget.sh` (new) | Billing budget with 50/90/100% email thresholds |
| `docs/operations/runbook.md` (new) | Re-run, backfill, rotate secrets, refresh Google Ads token, upgrade API version (monthly check), restore from backup |
| `docs/operations/monitoring-and-logging.md` (new) | Log fields, where to look, alert policies |
| `backend/tests/integration/jobs/test_retention.py` (new) | Old rows removed; recent kept; cascades correct; references set to NULL |
| `backend/tests/unit/datagen/test_rolling_manifest.py` (new) | Rolling window ends yesterday for a fixed clock; same day → same data |
| `backend/tests/unit/core/test_log_fields.py` (new) | Pipeline logs contain `run_id`, `account_id`, `duration_ms`, `status`; no field contains a token-shaped value |

**Files modified**

| File | Change |
| --- | --- |
| `backend/anometrics/jobs/pipeline.py` (mod) | Calls retention on Sundays; logs `pipeline_finished` with status and counts |
| `backend/anometrics/datagen/generator.py`, `sources/manifest.py` (mod) | Support `rolling_days` + `end: yesterday` |
| `deploy/cloudrun/pipeline.job.yaml` (mod) | Pipeline runs `demo_live` (dataset) plus any Google Ads test accounts |
| `docs/requirements/non-functional-requirements.md` (mod) | Verification notes for NFR-09/12/13 |

**Done by the end of this PR**
- A failed scheduled run emails the operator; the public demo always has data up to yesterday; old data is pruned; a budget alert exists.

**How to test**

| # | Command / action | Expected result |
| --- | --- | --- |
| 1 | `make test` | New tests pass |
| 2 | Temporarily break the pipeline job command, trigger it | Alert email to the operator within the policy window; restore the command |
| 3 | Open the demo the next morning | Overview shows yesterday's date as latest data |
| 4 | In Cloud Billing, view budgets | Budget with thresholds present |
| 5 | Run `anometrics pipeline` with a clock set to a Sunday in a test environment | Retention counts logged |

**Closes:** NFR-09, NFR-12, NFR-13; milestone **M7 exit** (with PR-23's three-morning check).

---

## M8 — Evaluation and release

### PR-25 — Evaluation command and report

| Milestone | Branch | Backlog | Stories / FRs | Depends on | Size |
| --- | --- | --- | --- | --- | --- |
| M8 | `eval/grid-and-report` | AN-100, AN-101, AN-102 | US-29; FR-26; PRD §8 | PR-07, PR-10 | L |

**Goal.** Measure detection quality on labelled data and choose default settings from evidence.

**Files added**

| File | Purpose |
| --- | --- |
| `backend/anometrics/evaluation/__init__.py` (new) | — |
| `backend/anometrics/evaluation/replay.py` (new) | Temporary schema per run; day-by-day ingest + detect with `--as-of` |
| `backend/anometrics/evaluation/matching.py` (new) | Matching rules from [dataset-manifest-spec §7.2](../data/dataset-manifest-spec.md#72-matching-a-detection-to-a-label); `level_shift` first-2-days rule |
| `backend/anometrics/evaluation/metrics.py` (new) | Precision (alert level), recall (label level; all and major), F1, median detection delay, false alarms per campaign-month, severity agreement, user-marked false positives |
| `backend/anometrics/evaluation/grid.py` (new) | Default grid: method × window (7/14/28) × threshold (2.5/3.0/3.5) × zero-conversion baseline (3/5) |
| `backend/anometrics/evaluation/report.py` (new) | Writes CSV + Markdown table with dataset ID, checksum, settings, commit hash |
| `data/manifests/synthetic_seasonal_v1.yaml`, `synthetic_small_v1.yaml`, `synthetic_shift_v1.yaml` (new) | Stress datasets |
| `data/labels/synthetic_*_v1.labels.csv` (new) | Generated labels |
| `docs/evaluation/experiment-log.md` (new) | One entry per run (auto-appended) |
| `docs/evaluation/results/*.csv` (new) | Raw results |
| `docs/evaluation/evaluation-report.md` (new) | Final report: method, datasets, tables, chosen defaults, limitations (R14), readability review result (AN-107) |
| `backend/tests/unit/evaluation/test_matching.py` (new) | Date window, metric match, zero-out via rule, level-shift handling |
| `backend/tests/unit/evaluation/test_metrics.py` (new) | Hand-built TP/FP/FN cases → exact precision/recall/F1/delay |
| `backend/tests/integration/evaluation/test_evaluate_mini.py` (new) | `evaluate` on `synthetic_mini` writes outputs with all columns and provenance (AC-29.1, AC-29.2) |

**Files modified**

| File | Change |
| --- | --- |
| `backend/anometrics/cli.py` (mod) | `anometrics evaluate --manifest PATH [--grid default|quick] [--out DIR]` |
| `Makefile` (mod) | `eval` target running all evaluation manifests |
| `backend/anometrics/db/models/settings.py` + migration `20270301_0007_defaults.py` (mod/new, only if defaults change) | New default values chosen from the report |
| `docs/planning/decision-log.md` (mod) | New entries superseding default values in D1/D2/D15 if the evidence says so; same-weekday baseline decision |
| `docs/detection/detection-method.md` (mod) | §11 updated with measured numbers (replacing the back-of-envelope estimate as the headline) |
| `docs/requirements/PRD.md` (mod) | §8 targets marked met / not met with links to the report |

**Done by the end of this PR**
- `make eval` produces reproducible tables; defaults are evidence-based and recorded; the report states limitations honestly.

**How to test**

| # | Command / action | Expected result |
| --- | --- | --- |
| 1 | `make test` | New unit and integration tests pass |
| 2 | `make eval` | Results CSVs and Markdown tables for every manifest; each row carries dataset ID, checksum and commit |
| 3 | Run `make eval` twice on the same commit | Identical numbers |
| 4 | Mark two alerts as false positive in the UI, re-run the report step | "User-marked false positives" count = 2 (AC-17.3) |
| 5 | Review `evaluation-report.md` | Each PRD §8 metric has a measured value, the dataset it came from, and a met/not-met note |

**Closes:** AC-10.3 (full `synthetic_v1`), AC-17.3, AC-29.1, AC-29.2.

---

### PR-26 — Release hardening and v1.0.0

| Milestone | Branch | Backlog | Stories / FRs | Depends on | Size |
| --- | --- | --- | --- | --- | --- |
| M8 | `release/v1-hardening` | AN-103 – AN-108 | NFR-03, NFR-06, NFR-10, NFR-14; PRD §9 | all | L |

**Goal.** Prove the non-functional requirements, finish the documentation and release v1.0.0.

**Files added**

| File | Purpose |
| --- | --- |
| `frontend/e2e/tests/accessibility.spec.ts` (new) | E2E-12 keyboard-only flow; E2E-13 chart table toggle; axe on every core page |
| `frontend/e2e/tests/mobile.spec.ts` (new) | E2E-14 at 360 px width |
| `frontend/lighthouserc.json` (new) | Lighthouse CI assertions for overview and alert pages (performance, accessibility ≥ targets) |
| `perf/locustfile.py` (new) | Load test of `/kpis`, `/series`, `/alerts` with a logged-in user on 50 campaigns × 365 days |
| `perf/README.md` (new) | How to run, how to read p95 |
| `backend/tests/integration/api/test_security_headers.py` (new) | API headers present; CORS rejects other origins |
| `backend/tests/integration/api/test_no_secrets_in_responses.py` (new) | No endpoint returns hashes, tokens or full recipient emails |
| `docs/deployment/local-setup.md` (new) | Fresh-clone to dashboard in 3 commands |
| `docs/operations/troubleshooting.md` (new) | Common errors and fixes (from integration doc §13 + real issues met) |
| `docs/user-guide/user-guide.md`, `docs/user-guide/faq.md` (new) | For P1/P2 users: reading the dashboard, acting on alerts, settings |
| `docs/portfolio/resume-entries.md`, `demo-script.md`, `interview-defence.md` (new) | Portfolio material using **measured** numbers only |
| `docs/testing/release-test-report.md` (new) | NFR results table, E2E matrix, evaluation summary, open defects |
| `docs/requirements/traceability-matrix.md` (new) | Generated from test markers: FR/NFR → story → AC → test → module |
| `backend/scripts/build_traceability.py` (new) | Builds the matrix from `@pytest.mark.ac(...)` markers and Playwright tags |

**Files modified**

| File | Change |
| --- | --- |
| `frontend/e2e/playwright.config.ts` (mod) | Projects for Chromium, Firefox, WebKit + a mobile viewport |
| `.github/workflows/e2e.yml` (mod) | Matrix over 3 engines; Lighthouse CI step |
| `.github/workflows/ci.yml` (mod) | `pip-audit`, `npm audit --audit-level=high`, Dockerfile lint (hadolint) |
| `backend/anometrics/main.py` (mod) | Security headers middleware for API responses |
| `README.md` (mod) | Final: pitch, live demo link, screenshots, architecture, how it works, evaluation headline (measured), setup, docs index, skills demonstrated, roadmap, licence, author |
| `CHANGELOG.md` (mod) | **1.0.0** section |
| `docs/requirements/PRD.md` (mod) | Release criteria checklist ticked with links to evidence |
| `docs/planning/risk-register.md` (mod) | Final statuses |

**Done by the end of this PR**
- All P0/P1 acceptance criteria pass; NFR targets measured and met (or exceptions logged); documentation complete; **v1.0.0** tagged and released with a demo video.

**How to test**

| # | Command / action | Expected result |
| --- | --- | --- |
| 1 | `make test` | Green with coverage gates |
| 2 | `make e2e` (all engines) | E2E-01 to E2E-15 pass on Chromium, Firefox, WebKit; no serious/critical axe issues |
| 3 | `locust -f perf/locustfile.py --headless -u 10 -r 2 -t 2m --host https://<api-url>` (warm instance) | p95 ≤ 800 ms for the three endpoints (NFR-06) |
| 4 | Lighthouse CI | Overview interactive ≤ 3 s; initial JS ≤ 500 kB compressed |
| 5 | CI security job | No high/critical findings without an accepted exception |
| 6 | Fresh clone on another machine, follow `local-setup.md` | Dashboard with alerts in ≤ 3 commands (NFR-08) |
| 7 | Keyboard-only and screen-reader spot check on alert detail | All actions reachable; severity announced as text |
| 8 | Check every item in [PRD §9 release criteria](../requirements/PRD.md#9-release-criteria-v1) | All ticked with evidence links → tag `v1.0.0` |

**Closes:** NFR-03, NFR-06, NFR-08 (final), NFR-10, NFR-14; milestone **M8 exit / v1.0.0**.

---
## Appendix A — Acceptance criteria → PR

Every one of the 74 acceptance criteria is closed by a named PR. Where two PRs are listed, the first delivers the backend/data part and the second the UI or full-dataset part.

| Criteria | Closed in | Criteria | Closed in |
| --- | --- | --- | --- |
| AC-01.1 – AC-01.4 | PR-17 | AC-15.1 – AC-15.4 | PR-20 |
| AC-02.1 | PR-13 → PR-17 | AC-16.1 | PR-10 |
| AC-02.2, AC-02.3 | PR-17 | AC-16.2 | PR-10 → PR-20 |
| AC-03.1 – AC-03.3 | PR-17 | AC-17.1, AC-17.2 | PR-18 |
| AC-04.1 – AC-04.3 | PR-21 | AC-17.3 | PR-25 |
| AC-05.1 | PR-21 → PR-23 | AC-18.1, AC-18.2 | PR-18 |
| AC-05.2 – AC-05.4 | PR-21 | AC-19.1 | PR-18 |
| AC-06.1, AC-06.4 | PR-06 | AC-20.1, AC-20.2 | PR-11 → PR-14 |
| AC-06.2, AC-06.3 | PR-05 | AC-20.3 | PR-11 |
| AC-07.1, AC-07.2 | PR-06 | AC-21.1, AC-21.3 | PR-11 → PR-15 |
| AC-08.1 – AC-08.3 | PR-06 | AC-21.2 | PR-16 |
| AC-09.1 | PR-06 | AC-22.1, AC-22.3 | PR-12 → PR-16 |
| AC-10.1 | PR-08 → PR-09 | AC-22.2 | PR-16 |
| AC-10.2, AC-10.4 | PR-08 | AC-23.1 | PR-12 → PR-16 |
| AC-10.3 | PR-10 (mini) → PR-25 (full) | AC-24.1, AC-24.2 | PR-19 |
| AC-11.1 – AC-11.3 | PR-09 | AC-25.1, AC-25.2 | PR-22 |
| AC-12.1 | PR-09 | AC-26.1, AC-26.2 | PR-22 |
| AC-12.2 | PR-08 | AC-27.1, AC-27.2 | PR-06 |
| AC-13.1 – AC-13.3 | PR-19 | AC-28.1, AC-28.2 | PR-07 |
| AC-14.1 | PR-09 → PR-10 | AC-29.1, AC-29.2 | PR-25 |

## Appendix B — End-to-end journeys → PR

| Journey | PR | Journey | PR |
| --- | --- | --- | --- |
| E2E-01 Log in → overview | PR-17 | E2E-09 Silent refresh | PR-17 |
| E2E-02 Spike on chart → detail | PR-16 | E2E-10 Logout | PR-17 |
| E2E-03 Alert filters + URL | PR-16 | E2E-11 Cross-account URL | PR-17 |
| E2E-04 Acknowledge with note | PR-18 | E2E-12 Keyboard-only | PR-26 |
| E2E-05 Mute campaign | PR-18 | E2E-13 Chart table toggle | PR-26 |
| E2E-06 Settings change | PR-19 | E2E-14 Phone viewport | PR-26 |
| E2E-07 Stale-data banner | PR-22 | E2E-15 Email link | PR-20 |
| E2E-08 Unread badge | PR-18 | | |

## Appendix C — Non-functional requirements → where they are proven

| NFR | First enabled | Proven / measured |
| --- | --- | --- |
| NFR-01 Timeliness | PR-10 (pipeline) | PR-23 (scheduled runs), PR-25 (detection delay) |
| NFR-02 Idempotency | PR-06, PR-10 | Triple-run and crash tests in PR-06/PR-10; PR-20 (notifications) |
| NFR-03 Security | PR-01, PR-17 | PR-23 (deploy controls), PR-26 (audits, headers) |
| NFR-04 Data isolation | PR-17 | `test_cross_account.py` (PR-17), E2E-11 |
| NFR-05 Explainability | PR-10 (minimal) | PR-20 (completeness + goldens), PR-25 (readability review) |
| NFR-06 Performance | PR-11 (SQL aggregation) | PR-26 (load test, Lighthouse) |
| NFR-07 Testability | PR-02 | PR-08/PR-09 coverage gates |
| NFR-08 Portability | PR-03 | PR-16 (fresh clone MVP), PR-23 (same images), PR-26 |
| NFR-09 Observability | PR-02 | PR-22 (jobs page), PR-24 (alerts) |
| NFR-10 Accessibility | PR-13 | PR-16 (axe), PR-26 (full suite) |
| NFR-11 Maintainability | PR-02, PR-03 | Every PR (CI gates) |
| NFR-12 Retention | PR-24 | `test_retention.py` |
| NFR-13 Cost | PR-23 | PR-24 (budget alert), `cost-and-quotas.md` |
| NFR-14 Compatibility | PR-16 (Chromium) | PR-26 (3 engines + mobile) |
| NFR-15 API lifecycle | PR-21 (pinned version) | PR-24 runbook monthly check |
| NFR-16 Privacy | PR-04 (schema) | PR-26 (`test_no_secrets_in_responses.py`), schema review |

## Appendix D — Reviewer checklist (paste into each PR)

- [ ] Linked: `AN-xxx`, US/FR/NFR IDs, and the AC IDs this PR closes
- [ ] Every file in this plan's *Files added/modified* for the PR is present (or the difference is explained)
- [ ] Tests named in the plan exist and pass; coverage gates met
- [ ] `make lint && make test` pass locally; CI green
- [ ] For UI PRs: screenshots (synthetic data only), keyboard check, axe clean
- [ ] For schema PRs: migration upgrades and downgrades cleanly
- [ ] For API PRs: `openapi/openapi.json` and `schema.d.ts` regenerated
- [ ] Docs updated as listed; decision log updated if a choice was made
- [ ] No secrets, tokens or real client data in code, logs, fixtures or screenshots
- [ ] `CHANGELOG.md` updated under **Unreleased**

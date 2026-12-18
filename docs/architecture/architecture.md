# Anometrics — Architecture

> How Anometrics is put together: the forces that shaped it, the system context, the containers and components, how it runs locally and in Google Cloud, the cross-cutting concerns (configuration, security, errors, time, logging), the technology stack and the repository layout.

| Field | Value |
| --- | --- |
| Document | `docs/architecture/architecture.md` |
| Version | 0.1 (draft) |
| Author | Diya Shrivastava |
| Last updated | 2026-12-17 |
| Related | [data-flow](data-flow.md) · [database-design](database-design.md) · [api-design](api-design.md) · [detection-method](../detection/detection-method.md) · [decision-log](../planning/decision-log.md) |

Diagrams use Mermaid so they render on GitHub. Colour key used in every diagram: **users orange · apps/UI blue · data green · jobs/pipelines yellow · external services grey**. (No AI component in v1, so purple is unused.)

---

## 1. Architectural drivers

These requirements shape the architecture more than any others.

| Driver | Source | Architectural consequence |
| --- | --- | --- |
| Same-day detection, once a day | NFR-01 | **Batch pipeline** triggered by a scheduler; no streaming infrastructure needed |
| Safe to re-run anything | NFR-02 | **Idempotent jobs**, upserts, unique keys, advisory locks, per-account transactions |
| Two very different data sources | FR-01 – FR-04 | **Source adapter** interface; the pipeline never knows which source it is using |
| Explainable, testable detection | NFR-05, NFR-07 | Detection is a **pure-function library** with no I/O, called by a thin job |
| Account-level data isolation | NFR-04 | Every repository query takes the **current user's account scope** |
| Near-zero cost | NFR-13 | **Scale-to-zero** containers (Cloud Run), jobs instead of always-on workers |
| One developer | Constraint | **Modular monolith** (one backend codebase, one image, several entry points) instead of microservices |

## 2. Architectural style

**Modular monolith + batch jobs.**

- One Python package (`anometrics`) contains every backend module. It is built into **one container image** that starts in different modes:
  - `api` → FastAPI web server (Cloud Run **service**).
  - `pipeline` → ingest → detect → notify, for all accounts (Cloud Run **job**, triggered daily).
  - CLI commands (`ingest`, `detect`, `notify`, `backfill`, `evaluate`, `users add`, `accounts add`) for operators and evaluation.
- The Angular frontend is a separate static build served by its own container.
- PostgreSQL is the only stateful component.

Why not microservices: the modules share one database and change together; splitting them would add network calls, deployments and failure modes with no benefit at this scale (decision **D11**).

---

## 3. System context (C4 level 1)

```mermaid
flowchart LR
    owner([P1 Small-business owner])
    am([P2 Agency account manager])
    an([P3 Analyst])
    op([P4 Operator])

    sys[Anometrics<br/>campaign monitoring<br/>and anomaly alerts]

    gads[Google Ads API]
    files[(CSV datasets<br/>+ manifests)]
    mail[Email provider]

    owner -->|reads alerts, dashboard| sys
    am -->|triages alerts| sys
    an -->|tunes settings, inspects| sys
    op -->|runs jobs, backfills| sys
    sys -->|reads campaign metrics<br/>OAuth2, GAQL| gads
    sys -->|loads| files
    sys -->|sends alert emails| mail
    mail -->|delivers| owner

    classDef user fill:#FDE7D3,stroke:#E8833A,color:#7A3E0F
    classDef ui fill:#DCEBFA,stroke:#2F75B5,color:#1F4E79
    classDef data fill:#DFF2E1,stroke:#3C9A4B,color:#1E5B28
    classDef ext fill:#ECECEC,stroke:#808080,color:#333333
    class owner,am,an,op user
    class sys ui
    class files data
    class gads,mail ext
```

| External system | What Anometrics uses | Direction |
| --- | --- | --- |
| **Google Ads API** | Read-only reporting (customer, campaign, daily metrics) | Outbound |
| **CSV datasets + manifests** | Synthetic or public data for demo and evaluation | Inbound files |
| **Email provider** | Sending alert emails (provider is open decision OD2) | Outbound |

---

## 4. Containers (C4 level 2)

```mermaid
flowchart TB
    user([Users<br/>browser / email])

    subgraph GCP[Google Cloud project · deployable boundary]
        direction TB
        fe[Frontend<br/>Angular SPA<br/>nginx container<br/>Cloud Run service]
        api[API<br/>FastAPI · Uvicorn<br/>Cloud Run service]
        job[Daily pipeline<br/>ingest → detect → notify<br/>Cloud Run job]
        sched[Cloud Scheduler<br/>daily trigger]
        sm[Secret Manager]
        db[(PostgreSQL<br/>managed)]
    end

    gads[Google Ads API]
    mail[Email provider]

    user -->|HTTPS| fe
    fe -->|REST/JSON, JWT| api
    api -->|SQL| db
    sched -->|run job| job
    job -->|SQL| db
    job -->|GAQL over gRPC| gads
    job -->|send| mail
    api -. reads secrets .-> sm
    job -. reads secrets .-> sm
    mail --> user

    classDef user fill:#FDE7D3,stroke:#E8833A,color:#7A3E0F
    classDef ui fill:#DCEBFA,stroke:#2F75B5,color:#1F4E79
    classDef data fill:#DFF2E1,stroke:#3C9A4B,color:#1E5B28
    classDef job fill:#FFF4CC,stroke:#C9A100,color:#6B5600
    classDef ext fill:#ECECEC,stroke:#808080,color:#333333
    class user user
    class fe,api ui
    class db,sm data
    class job,sched job
    class gads,mail ext
```

| Container | Technology | Responsibility | Scales |
| --- | --- | --- | --- |
| **Frontend** | Angular (v22 line), TypeScript strict, served by nginx | Screens, routing, charts, token handling | To zero |
| **API** | Python 3.12+, FastAPI, Uvicorn, SQLAlchemy 2, Pydantic 2 | Auth, read endpoints, alert status changes, settings, admin job triggers | To zero; max 2 instances for demo |
| **Daily pipeline job** | Same image as API, `pipeline` entry point | Ingest all accounts → detect → create alerts/notifications → send emails | One execution per day; tasks = 1 |
| **Scheduler** | Cloud Scheduler | Triggers the pipeline job at the configured time (default 06:30 Asia/Kolkata) | — |
| **Database** | PostgreSQL 16+ (managed; host = OD1) | All persistent data | — |
| **Secrets** | Secret Manager | OAuth credentials, DB password, JWT signing key, email API key | — |

Why one daily **pipeline** job instead of separate ingest and detect schedules: detection must run **after** ingest finishes. Chaining inside one job guarantees order without coordinating two schedules (decision **D16**). Separate CLI commands still exist for manual runs.

---

## 5. Components (C4 level 3) — backend

```mermaid
flowchart LR
    subgraph api_layer[api · FastAPI routers]
        r_auth[auth]
        r_acc[accounts]
        r_met[metrics]
        r_alert[alerts]
        r_set[settings]
        r_jobs[jobs/admin]
    end

    subgraph services[services · use cases]
        s_auth[AuthService]
        s_dash[DashboardService]
        s_alert[AlertService]
        s_set[SettingsService]
    end

    subgraph pipeline[jobs · batch entry points]
        j_ing[IngestJob]
        j_det[DetectJob]
        j_not[NotifyJob]
    end

    subgraph core_libs[pure libraries]
        detect[detect<br/>baseline · scoring · severity]
        tmpl[alerts.templates<br/>message rendering]
    end

    subgraph adapters[sources · adapters]
        src_if{{SourceAdapter}}
        src_g[GoogleAdsSource]
        src_c[CsvDatasetSource]
    end

    repo[repositories<br/>SQLAlchemy]
    db[(PostgreSQL)]
    mailer[Mailer<br/>SMTP / API]

    r_auth --> s_auth
    r_acc --> s_dash
    r_met --> s_dash
    r_alert --> s_alert
    r_set --> s_set
    r_jobs --> j_ing
    r_jobs --> j_det

    j_ing --> src_if
    src_if --> src_g
    src_if --> src_c
    j_ing --> repo
    j_det --> detect
    j_det --> repo
    j_not --> tmpl
    j_not --> mailer
    j_not --> repo
    s_alert --> tmpl
    s_auth --> repo
    s_dash --> repo
    s_alert --> repo
    s_set --> repo
    repo --> db

    classDef ui fill:#DCEBFA,stroke:#2F75B5,color:#1F4E79
    classDef data fill:#DFF2E1,stroke:#3C9A4B,color:#1E5B28
    classDef job fill:#FFF4CC,stroke:#C9A100,color:#6B5600
    classDef ext fill:#ECECEC,stroke:#808080,color:#333333
    class r_auth,r_acc,r_met,r_alert,r_set,r_jobs,s_auth,s_dash,s_alert,s_set ui
    class repo,db data
    class j_ing,j_det,j_not,detect,tmpl job
    class src_if,src_g,src_c,mailer ext
```

### 5.1 Module responsibilities and dependency rules

| Module | Responsibility | May depend on | Must **not** depend on |
| --- | --- | --- | --- |
| `api` | HTTP: routing, request/response models, auth dependency, error mapping | `services`, `jobs` (admin only), `core` | `repositories` directly, `sources` |
| `services` | Use cases: dashboards, alert workflow, settings | `repositories`, `alerts.templates`, `core` | `api`, FastAPI types |
| `jobs` | Batch orchestration, locking, run records | `sources`, `detect`, `alerts`, `repositories`, `core` | `api` |
| `detect` | Pure maths: baseline selection, z/MAD scoring, rules, severity | standard library, `numpy` | Database, network, settings loading |
| `alerts.templates` | Pure message rendering (text + HTML email) | `core.formatting` | Database, network |
| `alerts.mailer` | Sending email with retries | `core` | Database (status written by the job) |
| `sources` | Adapters returning a common `MetricRow` format | `google-ads` lib, `pandas`/`csv`, `core` | `repositories` |
| `repositories` | All SQL; scoping by account | SQLAlchemy, `core` | `api`, `services` |
| `core` | Config, logging, time utilities, money formatting, errors, IDs | — | Everything else |

The rule "pure libraries never do I/O" is what makes **NFR-07** achievable: detection and templates can be tested with plain inputs in milliseconds. Import rules are enforced with `import-linter` contracts in CI.

### 5.2 Source adapter contract

```python
class SourceAdapter(Protocol):
    name: str  # "google_ads" | "dataset"

    def list_accounts(self) -> list[AccountInfo]: ...
    def list_campaigns(self, account: AccountInfo) -> list[CampaignInfo]: ...
    def fetch_daily_metrics(
        self, account: AccountInfo, start: date, end: date
    ) -> Iterator[MetricRow]: ...
```

`MetricRow` = `(account_external_id, campaign_external_id, metric_date, impressions, clicks, cost_micros, conversions, conversion_value_micros)`. Everything after the adapter is identical for both sources (decision **D12**).

## 6. Components — frontend

| Area | Contents |
| --- | --- |
| **App shell** | Standalone components, router with lazy-loaded feature routes, header (account switcher, unread badge, user menu), stale-data banner |
| **Features** | `login`, `overview`, `campaign`, `alerts` (list + detail), `settings`, `jobs` |
| **Core services** | `AuthService` (in-memory access token, refresh on 401), `ApiClient` (typed, generated from OpenAPI), `AccountContext` (selected account, signals) |
| **State** | Angular **signals** for local and shared state; no global store library in v1 (decision **D17**) |
| **Charts** | Wrapped in one `TrendChartComponent` so the library (OD3) can be swapped |
| **Interceptors** | Auth header, 401 → refresh → retry once, error toasts |
| **Accessibility** | Angular CDK a11y utilities, focus management on route change, table alternative for charts |

API types are generated from the backend's OpenAPI document (`openapi-typescript` or equivalent) in CI, so frontend and backend cannot drift silently.

---

## 7. Deployment views

### 7.1 Local (Docker Compose)

| Service | Image | Port | Notes |
| --- | --- | --- | --- |
| `db` | `postgres:16` (or newer) | 5432 | Named volume; health check |
| `api` | `anometrics-backend` (dev target, hot reload) | 8000 | Runs migrations on start in dev only |
| `frontend` | Angular dev server | 4200 | Proxies `/api` to `api` |
| `scheduler` | `anometrics-backend` running a tiny cron loop | — | Calls `pipeline` daily; can be triggered manually |
| `mailpit` | Local mail catcher | 8025 | Captures alert emails for inspection |

Kept small on purpose so it runs comfortably on an 8 GB laptop.

### 7.2 Google Cloud

| Resource | Configuration |
| --- | --- |
| **Artifact Registry** | Stores `backend` and `frontend` images, tagged with git SHA |
| **Cloud Run service `anometrics-api`** | min instances 0, max 2, 512 MiB, concurrency 40, service account `sa-api` (read Secret Manager, connect DB) |
| **Cloud Run service `anometrics-web`** | nginx serving the Angular build; min 0, max 2 (hosting choice OD4) |
| **Cloud Run job `anometrics-pipeline`** | Command `anometrics pipeline`, tasks 1, max retries 1, timeout 30 min, service account `sa-pipeline` |
| **Cloud Scheduler** | Cron `30 6 * * *`, time zone Asia/Kolkata, calls the Cloud Run Admin API to run the job using `sa-scheduler` |
| **Secret Manager** | `GOOGLE_ADS_REFRESH_TOKEN`, `GOOGLE_ADS_CLIENT_ID`, `GOOGLE_ADS_CLIENT_SECRET`, `DB_PASSWORD`, `JWT_SIGNING_KEY`, `MAIL_API_KEY` |
| **Database** | Managed PostgreSQL (OD1); TLS required; private credentials |
| **Monitoring** | Cloud Logging (structured JSON), log-based alert on pipeline failure, billing budget alert |

Each service account has only the roles it needs (least privilege, NFR-03).

---

## 8. Cross-cutting concerns

### 8.1 Configuration
- `pydantic-settings` class `Settings` loads from environment variables; `.env` locally, Secret Manager–mounted env vars in the cloud.
- Every variable is listed in `docs/deployment/configuration.md` (planned) with default and purpose.
- Detection defaults (window, threshold, etc.) are **application defaults**; per-account overrides live in the `detection_settings` table.

### 8.2 Authentication and authorisation
- Login → short-lived **JWT access token** (15 min, kept in memory by the frontend) + **rotating refresh token** (7 days) in an `HttpOnly`, `Secure`, `SameSite=Strict` cookie. Refresh tokens are stored hashed in `refresh_tokens` so they can be revoked.
- FastAPI dependency `current_user` decodes the token; dependency `account_scope` loads the user's account IDs once per request; every repository read takes that scope.
- Admin endpoints (job triggers) require `users.is_admin`.

### 8.3 Error handling
- Domain errors are Python exceptions with a stable `code` (e.g. `AUTH_FAILED`, `QUOTA_EXHAUSTED`, `CHECKSUM_MISMATCH`, `INVALID_STATUS_TRANSITION`).
- The API maps them to **RFC 9457 problem details** JSON (see [api-design](api-design.md#4-errors)).
- Jobs catch errors **per account**, record them in `job_runs`, and continue with other accounts.

### 8.4 Time and dates
- All timestamps stored as `timestamptz` (UTC).
- `metric_date` is a plain `date` **in the account's time zone**, because ad platforms report days in the account's time zone.
- "Yesterday" is computed per account: `today_in(account.tz) − 1 day`.
- The frontend displays dates in the account's time zone and labels it.

### 8.5 Money
- Stored as integer **micros** (`BIGINT`), formatted only at the edge (templates, API presentation fields) using the account's currency and locale (e.g. `₹12,400` with Indian digit grouping for INR).

### 8.6 Logging and observability
- JSON logs via `structlog`: `timestamp, level, component, event, run_id | request_id, account_id, duration_ms`.
- Request ID middleware; run ID generated at job start and stored in `job_runs`.
- Health endpoints: `/health` (process up) and `/ready` (DB reachable).

### 8.7 Concurrency
- PostgreSQL **advisory locks** keyed on `(job_type, account_id)` stop two runs of the same job on the same account.
- Each account's ingest and detect writes happen inside one transaction per account and date range.

---

## 9. Technology stack

| Layer | Technology | Why |
| --- | --- | --- |
| Frontend | **Angular** (v22 line), TypeScript strict, Angular CDK, chart library (OD3) | Matches the target role; strong typing; signals for state |
| Backend | **Python 3.12+**, **FastAPI**, Pydantic 2, Uvicorn | Typed models and OpenAPI for free; same language as the data/detection code |
| Data access | **SQLAlchemy 2** (Core + ORM), **Alembic** | Mature, explicit SQL control, migrations |
| Database | **PostgreSQL 16+** | Relational integrity, upserts, window functions, advisory locks |
| Numerics | `numpy` (detection), plain `csv`/`pandas` in dataset tools only | Fast, well tested |
| Google Ads | Official **`google-ads`** Python client library, pinned to the version supporting the pinned API version | Handles gRPC, auth, retries metadata |
| Auth | `pyjwt`, `argon2-cffi` (or `pwdlib`) | Standard, well-reviewed primitives |
| Logging | `structlog` | Structured JSON logs |
| Testing | `pytest`, `hypothesis`, `pytest-cov`, Vitest (Angular unit), Playwright (E2E), axe-core | See [test-strategy](../testing/test-strategy.md) |
| Quality | `ruff`, `mypy`, `import-linter`, ESLint, Prettier | NFR-11 |
| Packaging | Docker multi-stage builds, `uv` for Python dependencies | Small images, reproducible lockfile |
| CI/CD | GitHub Actions; Workload Identity Federation to Google Cloud (no long-lived keys) | NFR-03 |
| Cloud | Cloud Run services + jobs, Cloud Scheduler, Secret Manager, Artifact Registry, Cloud Logging | Scale to zero, managed |

Exact versions are pinned in `pyproject.toml`/`uv.lock` and `package.json`/lockfile, not in this document.

---

## 10. Repository layout

```
anometrics/
├── backend/
│   ├── anometrics/
│   │   ├── api/            # routers, schemas, dependencies, error handlers
│   │   ├── services/       # dashboard, alerts, settings, auth use cases
│   │   ├── jobs/           # ingest, detect, notify, pipeline, backfill
│   │   ├── detect/         # PURE: baseline, scoring, rules, severity
│   │   ├── alerts/
│   │   │   ├── templates/  # PURE: message rendering (txt + html)
│   │   │   └── mailer.py
│   │   ├── sources/        # base.py, google_ads.py, csv_dataset.py
│   │   ├── repositories/   # SQL access, account scoping
│   │   ├── db/             # models, session, migrations (alembic/)
│   │   ├── core/           # config, logging, time, money, errors
│   │   └── cli.py          # Typer CLI entry point
│   ├── tests/              # unit/, integration/, fixtures/
│   ├── pyproject.toml
│   └── Dockerfile
├── frontend/
│   ├── src/app/            # core/, shared/, features/{overview,campaign,alerts,settings,jobs,login}
│   ├── e2e/                # Playwright tests
│   ├── package.json
│   └── Dockerfile
├── scripts/                # generate_synthetic.py, inject_anomalies.py helpers
├── data/                   # manifests (raw CSVs not committed)
├── deploy/                 # Cloud Run/Scheduler config, nginx.conf
├── docs/
├── docker-compose.yml
└── .github/workflows/      # ci.yml, deploy.yml
```

---

## 11. Quality attribute scenarios

| Quality | Scenario | Response | Measure |
| --- | --- | --- | --- |
| Reliability | The pipeline crashes after ingesting 2 of 3 accounts | Finished accounts are committed; failed account recorded; re-run processes only what's needed | No duplicates; re-run completes |
| Security | A logged-in user requests another account's alert by ID | Scope check fails → 404 | Cross-account test passes for all routes |
| Modifiability | A Meta Ads source is added later | New adapter implementing `SourceAdapter`; no change to detect/alerts | Change confined to `sources/` + config |
| Testability | A new detection rule is added | Unit tests with hand-made series; no DB | Tests run in < 5 s |
| Performance | Dashboard loads 50 campaigns × 365 days | SQL aggregation using indexes | p95 ≤ 800 ms |
| Operability | Refresh token revoked | Run `failed` with `AUTH_FAILED`; banner shown; runbook fix | Operator recovers in < 15 min |

## 12. Decisions referenced

D1–D22 and open decisions OD1–OD5 are recorded in the [decision log](../planning/decision-log.md). Key ones for this document: **D10** (jobs separate from the API), **D11** (modular monolith), **D12** (source adapters), **D16** (single daily pipeline job), **D17** (signals, no store library).

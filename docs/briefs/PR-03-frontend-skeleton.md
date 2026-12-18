# PR-03 — Frontend skeleton, Docker Compose and frontend CI

| Field | Value |
| --- | --- |
| Milestone | M0 Foundation |
| Branch | `ci/frontend-skeleton` |
| Backlog | AN-006, AN-007 |
| Requirements | NFR-08, NFR-11 |
| Depends on | PR-01 (PR-02 merged is assumed for the compose `api` service) |
| Size | M |

## 1. Goal

An Angular application with strict settings, linting and unit tests, and a one-command local stack (PostgreSQL, API, Angular dev server, Mailpit), all checked in CI.

## 2. Context

The backend skeleton exists (`/api/v1/health`). There is no frontend and no Docker setup.

## 3. Files

**Add**

| File | Content / responsibility |
| --- | --- |
| `frontend/` Angular workspace | Created with the Angular CLI (current major), project name `anometrics-web`, standalone, routing on, CSS, SSR off, strict mode on |
| `frontend/package.json` | Scripts: `start` (`ng serve --host 0.0.0.0 --proxy-config proxy.conf.json`), `build`, `test` (CLI unit runner, single run, coverage), `lint` (`ng lint`), `format:check` (`prettier --check "src/**/*.{ts,html,css}"`) |
| `frontend/angular.json` | Budgets: initial warning 500 kB, error 700 kB |
| `frontend/tsconfig*.json` | `strict`, `noImplicitOverride`, `noPropertyAccessFromIndexSignature`, `strictTemplates` |
| `frontend/eslint.config.js` | angular-eslint recommended + template accessibility rules |
| `frontend/.prettierrc`, `frontend/.prettierignore` | Single quotes, print width 100 |
| `frontend/proxy.conf.json` | `"/api": { "target": "http://localhost:8000", "secure": false }`; the target is overridable with env `API_PROXY_TARGET` (use a `proxy.conf.js` if needed) so that inside compose it points to `http://api:8000` |
| `frontend/src/app/app.ts`, `app.html`, `app.css` | Root standalone component `App`; template has `<h1 data-testid="app-title">Anometrics</h1>` and `<router-outlet />` |
| `frontend/src/app/app.config.ts` | `provideRouter(routes)`, `provideHttpClient(withFetch())` |
| `frontend/src/app/app.routes.ts` | Empty routes array (placeholder) |
| `frontend/src/app/app.spec.ts` | **Provided starter test, §5.1** |
| `frontend/src/styles.css` | CSS variables: colour palette (text, muted, surface, border, accent, critical, warning, info), spacing scale, `:focus-visible` outline |
| `frontend/Dockerfile` | Stage `dev`: Node LTS, `WORKDIR /app`, `npm ci`, `CMD ["npm","start"]` |
| `frontend/.dockerignore` | `node_modules`, `dist`, `.angular` |
| `backend/Dockerfile` | Stage `dev`: `python:3.12-slim`, install `uv`, `ENV UV_PROJECT_ENVIRONMENT=/opt/venv PATH=/opt/venv/bin:$PATH`, copy `pyproject.toml uv.lock`, `uv sync --frozen`, `WORKDIR /workspace/backend`, `CMD ["uvicorn","anometrics.main:create_app","--factory","--host","0.0.0.0","--port","8000","--reload"]` |
| `backend/.dockerignore` | `.venv`, caches |
| `docker-compose.yml` | Services below |
| `scripts/verify/pr-03.sh` | **Exact content in §6** |

**Compose services**

| Service | Settings |
| --- | --- |
| `db` | `postgres:16`; env `POSTGRES_USER=anometrics`, `POSTGRES_PASSWORD=anometrics`, `POSTGRES_DB=anometrics`; port `5432:5432`; volume `pgdata:/var/lib/postgresql/data`; healthcheck `pg_isready -U anometrics` every 2 s |
| `api` | build `./backend` target `dev`; volume `.:/workspace` (the whole repo, so the CLI can reach `data/` and `docs/`); env `ANOMETRICS_ENV=local`, `DATABASE_URL=postgresql+psycopg://anometrics:anometrics@db:5432/anometrics`, `DATABASE_URL_TEST=postgresql+psycopg://anometrics:anometrics@db:5432/anometrics_test`, `MAIL_HOST=mailpit`, `MAIL_PORT=1025`; `depends_on: db: condition: service_healthy`; port `8000:8000` |
| `web` | build `./frontend` target `dev`; volumes `./frontend:/app` and anonymous `/app/node_modules`; env `API_PROXY_TARGET=http://api:8000`; port `4200:4200`; depends on `api` |
| `mailpit` | `axllent/mailpit`; ports `1025:1025`, `8025:8025` |

**Modify**

| File | Change |
| --- | --- |
| `Makefile` | `bootstrap` adds `cd frontend && npm ci`; `lint` adds `cd frontend && npm run lint && npm run format:check`; `test-unit` adds `cd frontend && npm test`; `up` → `docker compose up -d --build`; `down` → `docker compose down`; `logs` → `docker compose logs -f --tail=100` |
| `.github/workflows/ci.yml` | Jobs `frontend-static` (setup-node with npm cache, `npm ci`, lint, format check, `npm run build`), `frontend-unit` (`npm test`), `compose-build` (`docker compose build`) |
| `README.md` | "Run everything with Docker": `make up`, then open `http://localhost:4200` |
| `CHANGELOG.md` | Unreleased: "Angular skeleton, Docker Compose stack, frontend CI" |

## 4. Implementation notes

- Keep the root component minimal; PR-13 replaces it with the application shell but must keep an element with `data-testid="app-title"` containing "Anometrics".
- The compose `api` container runs the CLI as `docker compose exec api anometrics …` from `/workspace/backend`, so paths like `../data/manifests/x.yaml` work.

## 5. Tests

### 5.1 Provided starter test — create exactly

`frontend/src/app/app.spec.ts`

```ts
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { App } from './app';

describe('App', () => {
  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [App],
      providers: [provideRouter([])],
    }).compileComponents();
  });

  it('renders the product name', () => {
    const fixture = TestBed.createComponent(App);
    fixture.detectChanges();
    const title = (fixture.nativeElement as HTMLElement).querySelector('[data-testid="app-title"]');
    expect(title?.textContent).toContain('Anometrics');
  });
});
```

### 5.2 Additional tests you must write

None beyond the starter test.

## 6. Verify script — create exactly

`scripts/verify/pr-03.sh`

```bash
#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-03 verification =="
need docker
need npm
need curl

step "install dependencies"  make bootstrap
step "lint (backend + frontend)" make lint
step "unit tests (backend + frontend)" make test-unit
step "production build of the frontend" bash -c "cd frontend && npm run build"
step "docker compose build" docker compose build
step "docker compose up" make up

info "waiting for services"
for _ in $(seq 1 120); do
  curl -fsS "$WEB_BASE" >/dev/null 2>&1 && curl -fsS "$API_BASE/health" >/dev/null 2>&1 && break
  sleep 1
done

state="$(docker compose ps --format '{{.Service}} {{.State}}' | sort | tr '\n' ' ')"
for svc in api db mailpit web; do expect_contains "service running: $svc" "$state" "$svc running"; done
docker compose ps db | grep -q "healthy" && pass "db healthy" || fail "db not healthy"

expect_eq "API health direct" "$(curl -fsS "$API_BASE/health")" '{"status":"ok"}'
expect_eq "API health through the Angular proxy" "$(curl -fsS "$WEB_BASE/api/v1/health")" '{"status":"ok"}'
expect_contains "Angular page served" "$(curl -fsS "$WEB_BASE")" "<app-root"
curl -fsS http://localhost:8025 >/dev/null && pass "Mailpit UI reachable" || fail "Mailpit not reachable"
docker compose exec -T api anometrics version | grep -qi anometrics && pass "CLI available in api container" || fail "CLI not on PATH in container"

echo "All PR-03 checks passed. (Stack left running; 'make down' to stop.)"
```

## 7. Manual checks before merge

| # | Check | Expected |
| --- | --- | --- |
| 1 | `bash scripts/verify/pr-03.sh` | All PASS |
| 2 | Open `http://localhost:4200` | Heading "Anometrics" |
| 3 | Edit `app.html`, save | Browser reloads with the change (dev server inside Docker) |
| 4 | `make down && make up` | Database volume persists; services return |
| 5 | Push; open PR | 5 CI jobs green; add the new ones as required checks |

## 8. PR description (paste)

> **PR-03 — Frontend skeleton and local stack.** Angular app (strict), ESLint/Prettier, unit tests, Docker Compose with PostgreSQL, API, Angular dev server and Mailpit, CI jobs `frontend-static`, `frontend-unit`, `compose-build`. Linked: AN-006, AN-007. Tested: `bash scripts/verify/pr-03.sh` all PASS. Locked test changes: none.

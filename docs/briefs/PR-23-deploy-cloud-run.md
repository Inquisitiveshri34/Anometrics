# PR-23 — Production images, Cloud Run, Cloud Scheduler and the deploy workflow

| Field | Value |
| --- | --- |
| Milestone | M7 Cloud |
| Branch | `deploy/cloud-run` |
| Backlog | AN-090 (closes OD1, OD4), AN-091 – AN-094 |
| Requirements | NFR-03, NFR-08, NFR-13; FR-02 (scheduled trigger) |
| Depends on | PR-22 |
| Size | L |

## 1. Goal

Anometrics runs by itself in Google Cloud: API and web on Cloud Run services, the daily pipeline as a Cloud Run job triggered by Cloud Scheduler, secrets in Secret Manager, deployed from GitHub with Workload Identity Federation (no long-lived keys), migrations applied before new code serves traffic.

## 2. Context

Read `docs/architecture/architecture.md` §7. **First close OD1 (database host) and OD4 (frontend hosting)** in the decision log with a dated cost check (`docs/deployment/cost-and-quotas.md`). The commands below assume OD4 = nginx on Cloud Run; adapt if you choose otherwise and say so in the PR.

## 3. Files

**Add**

| File | Responsibility |
| --- | --- |
| `deploy/nginx.conf` | Serves the Angular build; SPA fallback to `index.html`; gzip; headers: `Content-Security-Policy` (`default-src 'self'; connect-src 'self' <API origin>; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'`), `Strict-Transport-Security: max-age=31536000`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin`; `/api/` proxied to the API service URL (env-substituted) so the browser stays same-origin |
| `deploy/cloudrun/api.service.yaml` | Service: min 0, max 2, 512 MiB, concurrency 40, env from Secret Manager, service account `sa-api` |
| `deploy/cloudrun/web.service.yaml` | nginx service, min 0, max 2 |
| `deploy/cloudrun/pipeline.job.yaml` | Job: command `anometrics pipeline --source all`, tasks 1, max retries 1, timeout 30 min, `sa-pipeline` |
| `deploy/cloudrun/migrate.job.yaml` | Job: `anometrics db upgrade` with the migrator database role |
| `deploy/scripts/bootstrap-gcp.sh` | Idempotent one-time setup: enable APIs (Run, Scheduler, Secret Manager, Artifact Registry, IAM Credentials), Artifact Registry repo, service accounts `sa-api`, `sa-pipeline`, `sa-scheduler`, `sa-deployer` with least-privilege roles, Workload Identity pool + provider restricted to this repository, empty secrets |
| `deploy/scripts/scheduler.sh` | Creates/updates the Scheduler job `30 6 * * *`, time zone `Asia/Kolkata`, calling the Cloud Run Admin API to run `anometrics-pipeline` as `sa-scheduler` |
| `deploy/README.md` | Order of operations, what each script does, rollback (`gcloud run services update-traffic … --to-revisions …`) |
| `.github/workflows/deploy.yml` | On push to `main` after CI succeeds (`workflow_run`) and on manual dispatch: `google-github-actions/auth` with `workload_identity_provider` + `service_account` (**no `credentials_json`**) → build and push both images tagged with the commit SHA → run the migrate job and wait → deploy API and web → update the pipeline job image → smoke `curl -f <api>/api/v1/ready` |
| `backend/anometrics/jobs/runner_cloud.py` | `CloudRunJobRunner`: runs the pipeline job with argument overrides (used by admin endpoints when `ANOMETRICS_ENV=cloud`) |
| `docs/deployment/deployment-guide.md`, `docs/deployment/configuration.md`, `docs/deployment/cost-and-quotas.md` | First deploy, routine deploys; every environment variable; cost check (dated) and quotas |
| `backend/tests/acceptance/test_pr23_ready.py` | **Locked, §5.1** |
| `scripts/verify/pr-23.sh` | **Exact, §6** |

**Modify**

| File | Change |
| --- | --- |
| `backend/Dockerfile` | Multi-stage: `builder` (`uv sync --frozen --no-dev` into `/opt/venv`) → `runtime` (`python:3.12-slim`, non-root user `app` UID 10001, copies venv and package, `ENV PORT=8080`, `CMD uvicorn anometrics.main:create_app --factory --host 0.0.0.0 --port $PORT`); keep the `dev` target for compose |
| `frontend/Dockerfile` | Build context becomes the **repository root** (so it can copy `deploy/nginx.conf`): `build` stage (`npm ci && npm run build` in `frontend/`) → `runtime` (unprivileged nginx image listening on 8080, `deploy/nginx.conf` as an env-substituted template using `API_UPSTREAM`); keep the `dev` target |
| `docker-compose.yml` | `web.build` → `context: .`, `dockerfile: frontend/Dockerfile`, `target: dev` |
| `backend/anometrics/api/routers/health.py` | `GET /ready`: `SELECT 1` → 200 `{"status":"ready"}`, otherwise 503 problem `NOT_READY` |
| `backend/anometrics/core/config.py` | When `ANOMETRICS_ENV=cloud`: `JWT_SIGNING_KEY` (≥ 32 chars) and `DATABASE_URL` must be set explicitly, otherwise settings fail to load with a clear message |
| `backend/anometrics/api/routers/admin.py` | Use `CloudRunJobRunner` in cloud |
| `.github/workflows/ci.yml` | Build both production images on PRs (no push); `hadolint` on Dockerfiles |
| `docs/planning/decision-log.md` | **Close OD1 and OD4** |
| `README.md` | Architecture diagram; "Live demo" placeholder |
| `CHANGELOG.md` | Unreleased: "Cloud Run deployment, scheduler and deploy workflow" |

## 4. Implementation notes

- Same image for API and jobs (command override).
- Never print secrets in workflow logs; mask outputs.
- Budget alert is set in PR-24, but create the billing budget **before** the first deploy (manual step below).

## 5. Tests

### 5.1 Locked acceptance tests — create exactly, never edit

`backend/tests/acceptance/test_pr23_ready.py`

```python
"""PR-23 acceptance tests: readiness endpoint and cloud configuration guard rails."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from tests.helpers.db import reset_app_caches


@pytest.mark.integration
def test_ready_with_database(api):
    response = api.get("/ready", auth=False)
    assert response.status_code == 200 and response.json() == {"status": "ready"}


def test_ready_without_database_is_503(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://nobody:nothing@127.0.0.1:1/none?connect_timeout=1")
    reset_app_caches()
    from anometrics.main import create_app

    with TestClient(create_app()) as client:
        response = client.get("/api/v1/ready")
    assert response.status_code == 503 and response.json()["code"] == "NOT_READY"
    assert client.get("/api/v1/health").status_code == 200
    reset_app_caches()


def test_cloud_requires_a_real_signing_key(monkeypatch):
    monkeypatch.setenv("ANOMETRICS_ENV", "cloud")
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@db.example:5432/anometrics")
    monkeypatch.delenv("JWT_SIGNING_KEY", raising=False)
    reset_app_caches()
    from anometrics.core.config import get_settings

    with pytest.raises(Exception, match="JWT_SIGNING_KEY"):
        get_settings()
    monkeypatch.setenv("JWT_SIGNING_KEY", "short")
    reset_app_caches()
    with pytest.raises(Exception, match="JWT_SIGNING_KEY"):
        get_settings()
    monkeypatch.setenv("ANOMETRICS_ENV", "ci")
    reset_app_caches()
```

### 5.2 Additional tests you must write

- `CloudRunJobRunner` builds the right request (mock the client).
- A test that `deploy.yml` contains no `credentials_json` (string check).

## 6. Verify script — create exactly

`scripts/verify/pr-23.sh`

```bash
#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-23 verification (local part) =="
need docker
need curl

step "stack up" make up
for _ in $(seq 1 120); do curl -fsS "$API_BASE/health" >/dev/null 2>&1 && break; sleep 1; done
stack_up
step "lint" make lint
step "all tests" make test
step "PR-23 locked tests" bash -c "cd backend && uv run pytest tests/acceptance/test_pr23_ready.py -q"

step "build production API image" docker build --target runtime -t anometrics-api:verify backend
step "build production web image" docker build --target runtime -t anometrics-web:verify -f frontend/Dockerfile .
uid="$(docker run --rm --entrypoint id anometrics-api:verify -u)"
[ "$uid" != "0" ] && pass "API image runs as non-root ($uid)" || fail "API image runs as root"

net="$(docker compose ps -q db | xargs docker inspect -f '{{range $k, $v := .NetworkSettings.Networks}}{{$k}}{{end}}')"
docker rm -f anometrics-api-verify >/dev/null 2>&1 || true
docker run -d --name anometrics-api-verify --network "$net" -p 18080:8080 \
  -e ANOMETRICS_ENV=cloud -e JWT_SIGNING_KEY="$(head -c 48 /dev/urandom | base64)" \
  -e DATABASE_URL=postgresql+psycopg://anometrics:anometrics@db:5432/anometrics \
  -e APP_BASE_URL=http://localhost:18081 anometrics-api:verify >/dev/null
trap 'docker rm -f anometrics-api-verify anometrics-web-verify >/dev/null 2>&1 || true' EXIT
for _ in $(seq 1 60); do curl -fsS http://localhost:18080/api/v1/ready >/dev/null 2>&1 && break; sleep 1; done
expect_eq "production API /ready" "$(curl -fsS http://localhost:18080/api/v1/ready)" '{"status":"ready"}'

docker run -d --name anometrics-web-verify --network "$net" -p 18081:8080 \
  -e API_UPSTREAM=http://anometrics-api-verify:8080 anometrics-web:verify >/dev/null
for _ in $(seq 1 30); do curl -fsS http://localhost:18081/ >/dev/null 2>&1 && break; sleep 1; done
headers="$(curl -fsS -D - -o /dev/null http://localhost:18081/ | tr -d '\r' | tr 'A-Z' 'a-z')"
for h in "content-security-policy:" "strict-transport-security:" "x-content-type-options: nosniff" "referrer-policy:"; do
  expect_contains "web header $h" "$headers" "$h"
done
expect_contains "SPA fallback serves index.html" "$(curl -fsS http://localhost:18081/alerts/some-id)" "<app-root"

! grep -q "credentials_json" .github/workflows/deploy.yml && pass "deploy uses Workload Identity (no JSON key)" || fail "credentials_json found"
grep -q "workload_identity_provider" .github/workflows/deploy.yml && pass "WIF configured" || fail "WIF missing"
bash -n deploy/scripts/bootstrap-gcp.sh && bash -n deploy/scripts/scheduler.sh && pass "deploy scripts parse" || fail "deploy script syntax"
grep -qiE "OD1.*(closed|decided|accepted)" docs/planning/decision-log.md && grep -qiE "OD4.*(closed|decided|accepted)" docs/planning/decision-log.md \
  && pass "OD1 and OD4 recorded" || fail "close OD1 and OD4"

echo "Local PR-23 checks passed. Now do the cloud checks in section 7."
```

(`API_UPSTREAM` is the variable `deploy/nginx.conf` uses for the `/api/` proxy; name it exactly so.)

## 7. Manual checks before merge (cloud)

| # | Check | Expected |
| --- | --- | --- |
| 1 | `bash scripts/verify/pr-23.sh` | All PASS |
| 2 | Create a billing budget with email alerts in the Cloud console | Budget exists before any deploy |
| 3 | Run `deploy/scripts/bootstrap-gcp.sh` twice | Second run reports no changes |
| 4 | Put secrets into Secret Manager (`JWT_SIGNING_KEY`, `DATABASE_URL`/password, Google Ads, mail) | Secrets present; nothing in Git |
| 5 | Merge to `main` (or run the workflow manually from the branch) | Build → migrate → deploy → smoke all green |
| 6 | `curl -i https://<api-url>/api/v1/ready` | 200 |
| 7 | Open the web URL; check response headers in DevTools | CSP, HSTS, nosniff, Referrer-Policy present |
| 8 | Trigger the Scheduler job manually | A `pipeline` run appears on the Jobs page as `succeeded` |
| 9 | Over the next three mornings | Three consecutive scheduled runs `succeeded` (M7 exit) |

## 8. PR description (paste)

> **PR-23 — Cloud deployment.** Multi-stage non-root images, nginx with security headers and SPA fallback, Cloud Run services and jobs, Scheduler, Workload Identity deploy workflow with migrations first, `/ready`, cloud config guard rails; OD1 and OD4 decided. Linked: AN-090–AN-094. Tested: `bash scripts/verify/pr-23.sh` all PASS; cloud checks 2–8 done (3-morning check tracked in M7). Locked test changes: none.

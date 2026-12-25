# Troubleshooting

| Symptom | Cause | Fix |
| --- | --- | --- |
| `make migrate` says it cannot connect | The database container is still starting | Wait 10 seconds, run `docker compose ps`, then `make migrate` again |
| `make up` fails on port 5432, 8000, 4200 or 8025 | Another program uses the port | Stop it, or change the port mapping in `docker-compose.yml` |
| Login says "Incorrect email or password" for a demo user | The demo users do not exist yet, or `DEMO_PASSWORD` differs from `.env` | Run `make seed-demo` (or `seed-e2e`); sign in with the value of `DEMO_PASSWORD` |
| Login is blocked for a while | Too many failed attempts (lockout) | Wait for the lockout to end; local reset: `docker compose exec db psql -U anometrics -c "DELETE FROM login_attempts"` |
| Dashboard is empty | No data loaded, or the date range has no data | `make seed-demo`; the demo data ends in February 2026, so choose a range that includes it |
| Red banner "data is not up to date" | The last pipeline run failed, or nothing succeeded in 26 hours | Open the Jobs page, read the error of the failed run, fix it, then re-run (see the [runbook](runbook.md)) |
| Jobs page shows `AUTH_FAILED` for Google Ads | The OAuth refresh token expired (consent screen in *Testing*) | Follow "Refresh the Google Ads token" in the [runbook](runbook.md) |
| No emails arrive locally | Mailpit is not running, or email is switched off in Settings | `docker compose ps`; open <http://localhost:8025>; check the account's channels on the Settings page |
| `make e2e` is slow at the start | Each browser run starts with a reseed (about a minute) | Expected. `E2E_SKIP_SEED=1` skips the reseed when the data is already fresh |
| E2E tests fail with "Mailpit" or stale rows | Previous run left data behind | Run `make seed-e2e` again, or run the whole suite (it reseeds itself) |
| `make test-int` cannot create `anometrics_test` | The database container is not running | `make up`, then retry |
| `make api-client` leaves a diff | The API changed and the contract was not committed | Commit `openapi/openapi.json` and `frontend/src/app/core/api/schema.d.ts` |
| Cloud: `/api/v1/ready` returns 503 | The API cannot reach the database | Check `DATABASE_URL` (TLS, role) and the Cloud Run revision logs; see the [deployment guide](../deployment/deployment-guide.md) |
| Cloud: first request takes several seconds | Cold start (services scale to zero) | Send one request before a demo |
| `pip-audit` or `npm audit` fails in CI | A dependency has a known vulnerability | Upgrade the package (`uv lock --upgrade-package NAME`, `npm update NAME`); record an exception in the decision log only if no fix exists |

# deploy/

Everything needed to run Anometrics on Google Cloud. The full walkthrough is [docs/deployment/deployment-guide.md](../docs/deployment/deployment-guide.md).

| Path | What it is |
| --- | --- |
| `nginx.conf` | Template for the web image: serves the Angular build, SPA fallback, gzip, security headers, `/api/` proxied to `API_UPSTREAM` |
| `cloudrun/api.service.yaml`, `web.service.yaml` | Cloud Run services (min 0, max 2) |
| `cloudrun/pipeline.job.yaml` | The daily job: generates the rolling `demo_live` dataset, then `anometrics pipeline --source all --manifest …` |
| `cloudrun/migrate.job.yaml` | `anometrics db upgrade` with the migrator database role |
| `scripts/bootstrap-gcp.sh` | One-time, idempotent project setup |
| `scripts/monitoring.sh`, `scripts/budget.sh` | Failure alert policy, `/ready` uptime check; billing budget with 50 / 90 / 100 % alerts (see [monitoring](../docs/operations/monitoring-and-logging.md)) |
| `scripts/scheduler.sh` | Creates or updates the Scheduler job (06:30 `Asia/Kolkata`) |
| `../.github/workflows/deploy.yml` | The deploy workflow |

The YAML files contain `${PLACEHOLDERS}` that the workflow fills in with `envsubst`; they hold no secret values.

## Order of operations

1. Create the billing budget: `PROJECT_ID=… BILLING_ACCOUNT=… bash deploy/scripts/budget.sh` (or in the console).
2. `PROJECT_ID=… bash deploy/scripts/bootstrap-gcp.sh`. Safe to repeat; the second run prints "No changes".
3. Add secret values; set the GitHub repository variables the script prints.
4. Merge to `main` or run the *Deploy* workflow by hand.
5. `PROJECT_ID=… bash deploy/scripts/scheduler.sh`.

## What the deploy workflow does

Authenticates with Workload Identity Federation (no JSON key anywhere), builds and pushes both images tagged with the commit SHA, runs the migrate job and waits, deploys the API and the web, points the pipeline job at the new image, and calls `/api/v1/ready` on both.

## Rollback

```bash
gcloud run revisions list --service anometrics-api --region "$REGION"
gcloud run services update-traffic anometrics-api --region "$REGION" --to-revisions REVISION=100
# same for anometrics-web; for the job, re-run the deploy workflow on the earlier commit
```

Migrations are forward-only: keep each one compatible with the previous release.

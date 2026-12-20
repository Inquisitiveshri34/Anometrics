# Deployment guide

Anometrics runs on Google Cloud Run: `anometrics-api` and `anometrics-web` services, the `anometrics-pipeline` job started every morning by Cloud Scheduler, and the `anometrics-migrate` job run before each deploy. The database is an external managed PostgreSQL (OD1). Variables: [configuration](configuration.md). Costs: [cost-and-quotas](cost-and-quotas.md). Commands and rollback: [deploy/README.md](../../deploy/README.md).

## First deploy

1. **Billing budget.** In the Cloud console create a budget with email alerts on the billing account. Do this before anything else.
2. **Database.** Create the PostgreSQL project on the chosen host. Create two roles: `anometrics_migrator` (owns the schema, may create and alter tables) and `anometrics_app` (insert, update, delete, select on the tables). Require TLS.
3. **Bootstrap.** `PROJECT_ID=<id> bash deploy/scripts/bootstrap-gcp.sh` (twice: the second run must say "No changes"). It enables the APIs, creates the registry, service accounts, empty secrets and the Workload Identity setup for this repository only.
4. **Secrets.** Add a value to each secret (`printf %s "$VALUE" | gcloud secrets versions add NAME --data-file=-`). `JWT_SIGNING_KEY` must be at least 32 random characters. `DATABASE_URL` and `DATABASE_URL_MIGRATOR` are full `postgresql+psycopg://…?sslmode=require` URLs.
5. **GitHub variables.** Set the repository variables the script prints.
6. **Deploy.** Merge to `main` (CI passes, then *Deploy* runs) or run *Deploy* from the Actions tab. The order is fixed: build and push images, run the migrate job and wait, deploy the API, deploy the web, update the pipeline job, smoke test `/api/v1/ready`.
7. **Scheduler.** `PROJECT_ID=<id> bash deploy/scripts/scheduler.sh` (after the first deploy, because the job must exist). Daily at 06:30 `Asia/Kolkata`.
8. **Admin user and account.** Run the CLI as a one-off job override or from a trusted machine with the production `DATABASE_URL`: `anometrics users add … --admin`, `anometrics accounts add --google-ads …`.
9. **Check.** `curl -i <api-url>/api/v1/ready` returns 200; the web URL shows the security headers; start the Scheduler job once and see a `pipeline` run on the Jobs page.

## Routine deploys

Merge to `main`. Until the four `GCP_*` repository variables are set, the *Deploy* workflow skips itself with a notice (CI still runs). A failed migration stops the workflow before any service changes. Nothing is deployed when CI fails.

## Admin-triggered runs in the cloud

`POST /admin/jobs/pipeline` and `/backfill` start the Cloud Run job with other arguments through `CloudRunJobRunner`. Unlike a local run, the job process creates the run record a moment after the request returns, so the response carries a request id rather than the id of the run; the new run appears on the Jobs page when the job starts.

## Rollback

See the README: send traffic back to the previous revision of the service with `gcloud run services update-traffic`. Migrations are not rolled back automatically; write migrations so the previous version still works against the new schema.

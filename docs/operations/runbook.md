# Operations runbook

Everyday tasks for the operator. Commands run the `anometrics` CLI against the production database: from a trusted machine with `DATABASE_URL` set, or as a Cloud Run job with overridden arguments. Replace `$PROJECT_ID` and `$REGION` with your values.

## Re-run the pipeline

The daily job is `anometrics-pipeline` (Scheduler, 06:30 `Asia/Kolkata`). Every step is idempotent, so a re-run never duplicates rows or alerts.

```bash
gcloud run jobs execute anometrics-pipeline --region "$REGION" --project "$PROJECT_ID" --wait
```

Admins can also use **Run now** on the Jobs page. A failed run shows in the stale-data banner and, in the cloud, emails the operator (see [monitoring-and-logging.md](monitoring-and-logging.md)). Look at the `error_code` on the Jobs page first.

## Backfill a date range

```bash
anometrics backfill --account ACCOUNT_ID --from 2027-01-01 --to 2027-01-31 --dry-run   # look first
anometrics backfill --account ACCOUNT_ID --from 2027-01-01 --to 2027-01-31             # then save
```

At most 400 days; add `--notify` only when people should be emailed about the alerts it creates. Run it as a one-off job with `gcloud run jobs execute anometrics-pipeline --args=backfill,--account,ACCOUNT_ID,--from,…`.

## Retention

Retention runs by itself on every Sunday's pipeline run (a `retention` child run on the Jobs page). By hand, or for a past reference day:

```bash
anometrics retention run --dry-run [--as-of 2027-06-01]   # count what would go; nothing is deleted
anometrics retention run [--as-of 2027-06-01]
```

Rules (age is the only test, counted back from `--as-of`, default today UTC):

| Table | Deleted when |
| --- | --- |
| `daily_metrics` | older than 400 days |
| `alerts` | older than 730 days, even if still open; their events, notifications and attached anomalies go too |
| `anomalies` without an alert | older than 730 days |
| `job_runs` | started more than 90 days ago (child runs too) |
| `login_attempts` | older than 30 days |
| `refresh_tokens` | expired more than 30 days ago |

Never deleted: users, accounts, campaigns, settings and their history, mutes, and everything inside the windows. A dry run prints the counts per table, rolls back, and records no run. A real run is one transaction and records a `retention` run with the counts in `details`.

## Rotate a secret

1. Add a new version: `printf %s "$NEW_VALUE" | gcloud secrets versions add NAME --data-file=- --project "$PROJECT_ID"`.
2. Redeploy so running instances read it: run the *Deploy* workflow, or `gcloud run services update anometrics-api --region "$REGION" --update-env-vars ROTATED=$(date +%s)`.
3. Check `GET /api/v1/ready`, then disable the old version: `gcloud secrets versions disable OLD_VERSION --secret NAME`.

`JWT_SIGNING_KEY` (at least 32 random characters): rotating it signs everyone out once. `DATABASE_URL`: change the role password on the database host first, then add the new URL.

## Refresh the Google Ads token

Symptoms: runs for Google Ads accounts fail with an authentication error code (`GOOGLE_ADS_AUTH`) and the banner appears.

1. Create a new OAuth2 refresh token for the same client (OAuth consent screen in the Google Cloud console, or the OAuth playground with your own client ID and secret).
2. `printf %s "$TOKEN" | gcloud secrets versions add GOOGLE_ADS_REFRESH_TOKEN --data-file=-`.
3. Re-run the pipeline (above) and check the run succeeds. Never paste the token into a ticket, chat or log.

Tokens of an OAuth app left in "testing" mode expire after 7 days; publish the app (or use the test account only) to avoid that.

## Monthly Google Ads API version check

On the first of each month: open the Google Ads API release and sunset schedule, compare the sunset date of `ANOMETRICS_GOOGLE_ADS_API_VERSION` (default `v26`) with today, and plan the upgrade at least two months before it. To upgrade, follow `docs/data/google-ads-integration.md` (bump the library, set the new version, run the offline fake tests, then one run against the test account).

## Restore the database

1. Stop new writes: pause the Scheduler job (`gcloud scheduler jobs pause anometrics-daily-pipeline --location "$REGION"`).
2. Restore on the database host (point-in-time restore or a backup) into a **new** database, and check it.
3. Point `DATABASE_URL` (and `DATABASE_URL_MIGRATOR`) at it, redeploy, and call `/api/v1/ready`.
4. Run `anometrics db upgrade` (the migrate job) if the backup predates the latest migration.
5. Resume the Scheduler job and re-run the pipeline; ingest fills any missing days, because Google Ads reads reach back over the look-back window and `backfill` covers the rest.

Demo data needs no restore: `demo_live` is generated again on every run.

## Budget and monitoring setup

```bash
PROJECT_ID=… BILLING_ACCOUNT=… BUDGET_AMOUNT=5 bash deploy/scripts/budget.sh
PROJECT_ID=… OPERATOR_EMAIL=… API_HOST=… bash deploy/scripts/monitoring.sh
```

Both are safe to repeat.

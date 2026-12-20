# Monitoring and logging

## Log format

Every component writes one JSON object per line to standard output (Cloud Run sends it to Cloud Logging). Common fields:

| Field | Meaning |
| --- | --- |
| `timestamp` | UTC, ISO 8601 |
| `level` | `info`, `warning`, `error` |
| `component` | The module that logged (`anometrics.jobs.pipeline`) |
| `event` | What happened, in `snake_case` for events that are monitored |
| `run_id` | The job run, on every line of a pipeline, ingest, detect or notify run (also stored in `job_runs`) |
| `request_id` | The API request (API lines only) |
| `account_id` | The account, where one applies |

Secrets are never logged: not `JWT_SIGNING_KEY`, `GOOGLE_ADS_*`, `MAIL_PASSWORD` or `DATABASE_URL`. A test scans a pipeline run's output for them.

### The `pipeline_finished` event

Written once at the end of every pipeline run, including runs that failed or that could not start:

| Field | Meaning |
| --- | --- |
| `status` | `succeeded`, `partial` or `failed` |
| `run_id` | The pipeline run |
| `duration_ms` | Wall-clock time |
| `anomalies_created`, `alerts_created`, `notifications_sent`, `notifications_failed`, `rows_upserted` | Counts (not on failures) |
| `error_code` | On failures |

`level` is `info` when it succeeded, `warning` for `partial` and `error` for `failed`.

Other events worth knowing: `retention finished` (counts per table), `retention step failed` (Sunday retention; the pipeline becomes `partial`), `run failed before it started`.

## Where to look

- **Jobs page** in the app: last 30 runs, per-account results, error codes.
- **Cloud Logging** (job `anometrics-pipeline`): `resource.type="cloud_run_job" jsonPayload.event="pipeline_finished"`; for one run add `jsonPayload.run_id="…"`.
- **Cloud Monitoring** alert policies, below.
- **Billing**: the budget emails, and the billing report (check it after the first week).

## Alert policies

Created by `deploy/scripts/monitoring.sh`; all email the operator.

| Policy | Fires when |
| --- | --- |
| Anometrics pipeline failed | The log-based metric `anometrics_pipeline_failed` (`event="pipeline_finished"` and `status != "succeeded"`) counts at least one line in 5 minutes. Repeats at most hourly. |
| Anometrics API not ready | The uptime check on `/api/v1/ready` (every 5 minutes) has failed for 10 minutes. |

A job that crashes before it logs anything (for example a wrong argument) still ends in a failed Cloud Run execution; the stale-data banner and the "nothing succeeded in 26 hours" rule cover that case in the app.

A billing budget (`deploy/scripts/budget.sh`) emails at 50, 90 and 100 % of the monthly amount.

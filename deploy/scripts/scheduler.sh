#!/usr/bin/env bash
# Creates or updates the Cloud Scheduler job that runs the daily pipeline at 06:30 IST.
#
#   PROJECT_ID=my-project bash deploy/scripts/scheduler.sh
#
# Run it after the first deploy (the Cloud Run job `anometrics-pipeline` must exist). Scheduler
# calls the Cloud Run Admin API as sa-scheduler, which may only run that one job.
set -euo pipefail

: "${PROJECT_ID:?set PROJECT_ID to the Google Cloud project id}"
REGION="${REGION:-asia-south1}"
JOB="${CLOUD_RUN_PIPELINE_JOB:-anometrics-pipeline}"
SCHEDULER_JOB="${SCHEDULER_JOB:-anometrics-daily-pipeline}"
SCHEDULE="${SCHEDULE:-30 6 * * *}"
TIME_ZONE="${TIME_ZONE:-Asia/Kolkata}"
SA="sa-scheduler@${PROJECT_ID}.iam.gserviceaccount.com"
URI="https://run.googleapis.com/v2/projects/${PROJECT_ID}/locations/${REGION}/jobs/${JOB}:run"

command -v gcloud >/dev/null || { echo "gcloud is not installed" >&2; exit 1; }
G() { gcloud --project "$PROJECT_ID" --quiet "$@"; }

# sa-scheduler may run this one job and nothing else (roles/run.invoker carries run.jobs.run).
G run jobs add-iam-policy-binding "$JOB" --region "$REGION" \
  --member "serviceAccount:${SA}" --role roles/run.invoker >/dev/null
echo "sa-scheduler may run ${JOB}"

if G scheduler jobs describe "$SCHEDULER_JOB" --location "$REGION" >/dev/null 2>&1; then verb=update; else verb=create; fi
G scheduler jobs "$verb" http "$SCHEDULER_JOB" --location "$REGION" \
  --schedule "$SCHEDULE" --time-zone "$TIME_ZONE" \
  --uri "$URI" --http-method POST \
  --oauth-service-account-email "$SA" \
  --attempt-deadline 60s >/dev/null
echo "Scheduler job ${SCHEDULER_JOB} ${verb}d: '${SCHEDULE}' ${TIME_ZONE} -> ${JOB}"

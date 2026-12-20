#!/usr/bin/env bash
# Creates or updates the failure alert and the uptime check (safe to repeat).
#
#   PROJECT_ID=my-project OPERATOR_EMAIL=me@example.com API_HOST=anometrics-api-xxxx.a.run.app \
#     bash deploy/scripts/monitoring.sh
#
# 1. Log-based metric `anometrics_pipeline_failed`: log lines with event="pipeline_finished" and
#    status other than "succeeded" (written by `anometrics pipeline`).
# 2. Email notification channel for the operator.
# 3. Alert policy: fires when the metric counts at least one line in 5 minutes.
# 4. Uptime check on https://$API_HOST/api/v1/ready every 5 minutes, with its own alert policy.
#
# Nothing here reads or writes secret values.
set -euo pipefail

: "${PROJECT_ID:?set PROJECT_ID to the Google Cloud project id}"
: "${OPERATOR_EMAIL:?set OPERATOR_EMAIL to the address that receives alerts}"
: "${API_HOST:?set API_HOST to the API host name (no scheme), e.g. anometrics-api-xxxx.a.run.app}"
REGION="${REGION:-asia-south1}"
METRIC="${METRIC:-anometrics_pipeline_failed}"
CHANNEL_NAME="${CHANNEL_NAME:-Anometrics operator email}"
POLICY_NAME="${POLICY_NAME:-Anometrics pipeline failed}"
UPTIME_NAME="${UPTIME_NAME:-Anometrics API ready}"
UPTIME_POLICY_NAME="${UPTIME_POLICY_NAME:-Anometrics API not ready}"

command -v gcloud >/dev/null || { echo "gcloud is not installed" >&2; exit 1; }
G() { gcloud --project "$PROJECT_ID" --quiet "$@"; }
tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT

# 1. Log-based metric --------------------------------------------------------------------------
FILTER='resource.type=("cloud_run_job" OR "cloud_run_revision") AND jsonPayload.event="pipeline_finished" AND jsonPayload.status!="succeeded"'
if G logging metrics describe "$METRIC" >/dev/null 2>&1; then verb=update; else verb=create; fi
G logging metrics "$verb" "$METRIC" --description "Pipeline runs that did not succeed" \
  --log-filter "$FILTER" >/dev/null
echo "log-based metric $METRIC ${verb}d"

# 2. Email channel -----------------------------------------------------------------------------
channel="$(G alpha monitoring channels list --filter="displayName=\"$CHANNEL_NAME\"" --format='value(name)' | head -n1)"
if [ -z "$channel" ]; then
  channel="$(G alpha monitoring channels create --display-name "$CHANNEL_NAME" --type email \
    --channel-labels "email_address=$OPERATOR_EMAIL" --format='value(name)')"
  echo "notification channel created"
else
  G alpha monitoring channels update "$channel" --channel-labels "email_address=$OPERATOR_EMAIL" >/dev/null
  echo "notification channel already there (address refreshed)"
fi

# upsert_policy NAME FILE -> creates the policy or replaces the one with that display name
upsert_policy() {
  local name="$1" file="$2" existing
  existing="$(G alpha monitoring policies list --filter="displayName=\"$name\"" --format='value(name)' | head -n1)"
  if [ -n "$existing" ]; then
    G alpha monitoring policies update "$existing" --policy-from-file "$file" >/dev/null
    echo "alert policy '$name' updated"
  else
    G alpha monitoring policies create --policy-from-file "$file" >/dev/null
    echo "alert policy '$name' created"
  fi
}

# 3. Pipeline-failure policy -------------------------------------------------------------------
cat >"$tmp/pipeline.json" <<JSON
{
  "displayName": "$POLICY_NAME",
  "combiner": "OR",
  "notificationChannels": ["$channel"],
  "documentation": {
    "content": "A pipeline run finished with a status other than succeeded. Open Cloud Logging and filter jsonPayload.event=\"pipeline_finished\"; then see docs/operations/runbook.md (re-run).",
    "mimeType": "text/markdown"
  },
  "conditions": [{
    "displayName": "pipeline_finished with status != succeeded",
    "conditionThreshold": {
      "filter": "metric.type=\"logging.googleapis.com/user/$METRIC\" AND resource.type=\"cloud_run_job\"",
      "comparison": "COMPARISON_GT",
      "thresholdValue": 0,
      "duration": "0s",
      "aggregations": [{"alignmentPeriod": "300s", "perSeriesAligner": "ALIGN_SUM"}],
      "trigger": {"count": 1}
    }
  }],
  "alertStrategy": {"notificationRateLimit": {"period": "3600s"}, "autoClose": "86400s"}
}
JSON
upsert_policy "$POLICY_NAME" "$tmp/pipeline.json"

# 4. Uptime check on /api/v1/ready + its policy ------------------------------------------------
if [ -z "$(G monitoring uptime list-configs --filter="displayName=\"$UPTIME_NAME\"" --format='value(name)' 2>/dev/null | head -n1)" ]; then
  G monitoring uptime create "$UPTIME_NAME" --resource-type uptime-url \
    --resource-labels "host=$API_HOST,project_id=$PROJECT_ID" \
    --protocol https --path /api/v1/ready --period 5 --timeout 10 >/dev/null
  echo "uptime check '$UPTIME_NAME' created"
else
  echo "uptime check '$UPTIME_NAME' already there"
fi
cat >"$tmp/uptime.json" <<JSON
{
  "displayName": "$UPTIME_POLICY_NAME",
  "combiner": "OR",
  "notificationChannels": ["$channel"],
  "documentation": {
    "content": "GET /api/v1/ready failed twice in a row (database unreachable or the API is down). See docs/operations/runbook.md.",
    "mimeType": "text/markdown"
  },
  "conditions": [{
    "displayName": "API /ready check failing",
    "conditionAbsent": {
      "filter": "metric.type=\"monitoring.googleapis.com/uptime_check/check_passed\" AND metric.label.check_id=starts_with(\"anometrics-api-ready\") AND resource.type=\"uptime_url\"",
      "duration": "600s"
    }
  }]
}
JSON
echo "note: the uptime policy matches check ids starting with 'anometrics-api-ready'; Cloud Monitoring"
echo "      assigns the id, so open the policy once and pick the check if it shows no data."
upsert_policy "$UPTIME_POLICY_NAME" "$tmp/uptime.json"
echo "monitoring ready for ${PROJECT_ID} (${REGION})"

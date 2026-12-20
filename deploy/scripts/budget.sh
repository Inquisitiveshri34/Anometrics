#!/usr/bin/env bash
# Creates or updates the billing budget with 50 / 90 / 100 % email alerts (safe to repeat).
#
#   PROJECT_ID=my-project BILLING_ACCOUNT=XXXXXX-XXXXXX-XXXXXX BUDGET_AMOUNT=5 \
#     bash deploy/scripts/budget.sh
#
# The budget covers this project only. Email goes to the billing account administrators and to
# any monitoring channel in NOTIFICATION_CHANNELS (full resource names, comma separated).
set -euo pipefail

: "${PROJECT_ID:?set PROJECT_ID to the Google Cloud project id}"
: "${BILLING_ACCOUNT:?set BILLING_ACCOUNT to the billing account id (XXXXXX-XXXXXX-XXXXXX)}"
BUDGET_AMOUNT="${BUDGET_AMOUNT:-5}"
CURRENCY="${CURRENCY:-USD}"
BUDGET_NAME="${BUDGET_NAME:-Anometrics monthly budget}"
NOTIFICATION_CHANNELS="${NOTIFICATION_CHANNELS:-}"

command -v gcloud >/dev/null || { echo "gcloud is not installed" >&2; exit 1; }

project_number="$(gcloud projects describe "$PROJECT_ID" --format='value(projectNumber)')"
args=(--billing-account "$BILLING_ACCOUNT" --display-name "$BUDGET_NAME"
      --budget-amount "${BUDGET_AMOUNT}${CURRENCY}" --filter-projects "projects/${project_number}"
      --threshold-rule percent=0.5 --threshold-rule percent=0.9 --threshold-rule percent=1.0)
[ -n "$NOTIFICATION_CHANNELS" ] && args+=(--notifications-rule-monitoring-notification-channels "$NOTIFICATION_CHANNELS")

existing="$(gcloud billing budgets list --billing-account "$BILLING_ACCOUNT" \
  --filter="displayName=\"$BUDGET_NAME\"" --format='value(name)' | head -n1)"
if [ -n "$existing" ]; then
  gcloud billing budgets update "$existing" "${args[@]}" >/dev/null
  echo "budget '$BUDGET_NAME' updated: ${BUDGET_AMOUNT} ${CURRENCY}, alerts at 50%, 90%, 100%"
else
  gcloud billing budgets create "${args[@]}" >/dev/null
  echo "budget '$BUDGET_NAME' created: ${BUDGET_AMOUNT} ${CURRENCY}, alerts at 50%, 90%, 100%"
fi

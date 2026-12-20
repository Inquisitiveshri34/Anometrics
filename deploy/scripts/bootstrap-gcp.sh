#!/usr/bin/env bash
# One-time (and safe to repeat) setup of the Google Cloud project for Anometrics.
#
#   PROJECT_ID=my-project bash deploy/scripts/bootstrap-gcp.sh
#
# Creates only what is missing and says so; a second run reports "no changes". It never reads or
# writes secret VALUES: it creates the empty secrets, you add versions (see deploy/README.md).
# It does NOT create the billing budget (do that in the console first; see the README).
set -euo pipefail

: "${PROJECT_ID:?set PROJECT_ID to the Google Cloud project id}"
REGION="${REGION:-asia-south1}"
GITHUB_REPO="${GITHUB_REPO:-Inquisitiveshri34/anometrics}"
AR_REPO="${AR_REPO:-anometrics}"
POOL="${POOL:-github}"
PROVIDER="${PROVIDER:-github-actions}"

command -v gcloud >/dev/null || { echo "gcloud is not installed" >&2; exit 1; }

changes=0
created() { echo "  + $1"; changes=$((changes + 1)); }
exists() { echo "  = $1 (already there)"; }
sa_email() { echo "$1@${PROJECT_ID}.iam.gserviceaccount.com"; }
G() { gcloud --project "$PROJECT_ID" --quiet "$@"; }

echo "Project ${PROJECT_ID}, region ${REGION}, repository ${GITHUB_REPO}"

echo "APIs"
enabled="$(G services list --enabled --format='value(config.name)')"
for api in run.googleapis.com cloudscheduler.googleapis.com secretmanager.googleapis.com \
           artifactregistry.googleapis.com iamcredentials.googleapis.com iam.googleapis.com \
           cloudresourcemanager.googleapis.com sts.googleapis.com; do
  if grep -qx "$api" <<<"$enabled"; then exists "$api"; else G services enable "$api" >/dev/null; created "$api enabled"; fi
done

echo "Artifact Registry"
if G artifacts repositories describe "$AR_REPO" --location "$REGION" >/dev/null 2>&1; then exists "repository $AR_REPO"
else G artifacts repositories create "$AR_REPO" --repository-format docker --location "$REGION" \
       --description "Anometrics images" >/dev/null; created "repository $AR_REPO"; fi

echo "Service accounts"
for sa in sa-api sa-pipeline sa-migrate sa-scheduler sa-deployer; do
  if G iam service-accounts describe "$(sa_email "$sa")" >/dev/null 2>&1; then exists "$sa"
  else G iam service-accounts create "$sa" --display-name "Anometrics $sa" >/dev/null; created "$sa"; fi
done

# bind_project ROLE SA  -> grants a project role once
bind_project() {
  local role="$1" member
  member="serviceAccount:$(sa_email "$2")"
  if [ -n "$(G projects get-iam-policy "$PROJECT_ID" --flatten='bindings[].members' \
        --filter="bindings.role=$role AND bindings.members=$member" --format='value(bindings.role)')" ]; then
    exists "$2 has $role"
  else G projects add-iam-policy-binding "$PROJECT_ID" --member "$member" --role "$role" >/dev/null; created "$2 gets $role"; fi
}
# bind_secret SECRET SA -> lets SA read that one secret
bind_secret() {
  local secret="$1" member
  member="serviceAccount:$(sa_email "$2")"
  if [ -n "$(G secrets get-iam-policy "$secret" --flatten='bindings[].members' \
        --filter="bindings.role=roles/secretmanager.secretAccessor AND bindings.members=$member" \
        --format='value(bindings.role)')" ]; then exists "$2 reads $secret"
  else G secrets add-iam-policy-binding "$secret" --member "$member" \
         --role roles/secretmanager.secretAccessor >/dev/null; created "$2 reads $secret"; fi
}

echo "Secrets (empty; add versions yourself)"
SECRETS="JWT_SIGNING_KEY DATABASE_URL DATABASE_URL_MIGRATOR MAIL_USERNAME MAIL_PASSWORD
GOOGLE_ADS_CLIENT_ID GOOGLE_ADS_CLIENT_SECRET GOOGLE_ADS_REFRESH_TOKEN GOOGLE_ADS_LOGIN_CUSTOMER_ID"
for secret in $SECRETS; do
  if G secrets describe "$secret" >/dev/null 2>&1; then exists "$secret"
  else G secrets create "$secret" --replication-policy automatic >/dev/null; created "$secret"; fi
done

echo "Least-privilege roles"
for secret in JWT_SIGNING_KEY DATABASE_URL MAIL_USERNAME MAIL_PASSWORD; do bind_secret "$secret" sa-api; done
for secret in JWT_SIGNING_KEY DATABASE_URL MAIL_USERNAME MAIL_PASSWORD GOOGLE_ADS_CLIENT_ID \
              GOOGLE_ADS_CLIENT_SECRET GOOGLE_ADS_REFRESH_TOKEN GOOGLE_ADS_LOGIN_CUSTOMER_ID; do
  bind_secret "$secret" sa-pipeline
done
for secret in JWT_SIGNING_KEY DATABASE_URL_MIGRATOR; do bind_secret "$secret" sa-migrate; done
# The API starts pipeline/backfill runs (with argument overrides) from the admin endpoints.
bind_project roles/run.jobsExecutorWithOverrides sa-api
# The deployer builds, pushes and deploys; it may act as the three runtime accounts only.
bind_project roles/run.admin sa-deployer
bind_project roles/artifactregistry.writer sa-deployer
for runtime in sa-api sa-pipeline sa-migrate; do
  member="serviceAccount:$(sa_email sa-deployer)"
  if [ -n "$(G iam service-accounts get-iam-policy "$(sa_email "$runtime")" --flatten='bindings[].members' \
        --filter="bindings.role=roles/iam.serviceAccountUser AND bindings.members=$member" --format='value(bindings.role)')" ]; then
    exists "sa-deployer may act as $runtime"
  else G iam service-accounts add-iam-policy-binding "$(sa_email "$runtime")" --member "$member" \
         --role roles/iam.serviceAccountUser >/dev/null; created "sa-deployer may act as $runtime"; fi
done

echo "Workload Identity Federation (GitHub -> sa-deployer, this repository only)"
project_number="$(G projects describe "$PROJECT_ID" --format='value(projectNumber)')"
if G iam workload-identity-pools describe "$POOL" --location global >/dev/null 2>&1; then exists "pool $POOL"
else G iam workload-identity-pools create "$POOL" --location global --display-name "GitHub" >/dev/null; created "pool $POOL"; fi
if G iam workload-identity-pools providers describe "$PROVIDER" --location global --workload-identity-pool "$POOL" >/dev/null 2>&1; then
  exists "provider $PROVIDER"
else
  G iam workload-identity-pools providers create-oidc "$PROVIDER" --location global --workload-identity-pool "$POOL" \
    --issuer-uri "https://token.actions.githubusercontent.com" \
    --attribute-mapping "google.subject=assertion.sub,attribute.repository=assertion.repository" \
    --attribute-condition "assertion.repository == '${GITHUB_REPO}'" >/dev/null
  created "provider $PROVIDER (only ${GITHUB_REPO})"
fi
principal="principalSet://iam.googleapis.com/projects/${project_number}/locations/global/workloadIdentityPools/${POOL}/attribute.repository/${GITHUB_REPO}"
if [ -n "$(G iam service-accounts get-iam-policy "$(sa_email sa-deployer)" --flatten='bindings[].members' \
      --filter="bindings.role=roles/iam.workloadIdentityUser AND bindings.members=$principal" --format='value(bindings.role)')" ]; then
  exists "repository may impersonate sa-deployer"
else G iam service-accounts add-iam-policy-binding "$(sa_email sa-deployer)" --member "$principal" \
       --role roles/iam.workloadIdentityUser >/dev/null; created "repository may impersonate sa-deployer"; fi

echo
if [ "$changes" -eq 0 ]; then echo "No changes."; else echo "$changes change(s) made."; fi
echo
echo "Set these GitHub repository variables (Settings > Secrets and variables > Actions > Variables):"
echo "  GCP_PROJECT_ID=${PROJECT_ID}   GCP_REGION=${REGION}"
echo "  GCP_WORKLOAD_IDENTITY_PROVIDER=projects/${project_number}/locations/global/workloadIdentityPools/${POOL}/providers/${PROVIDER}"
echo "  GCP_DEPLOYER_SERVICE_ACCOUNT=$(sa_email sa-deployer)"
echo "  MAIL_HOST, MAIL_PORT, MAIL_FROM, MAIL_USE_TLS (not secret)"

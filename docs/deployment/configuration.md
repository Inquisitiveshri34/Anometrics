# Configuration

Every environment variable the application reads. Locally they come from `.env` (git-ignored) or the compose file; in Google Cloud from the Cloud Run service files in `deploy/cloudrun/` and Secret Manager. "Secret" means the value is stored in Secret Manager and never in Git, logs or workflow output.

## Application

| Variable | Default | Secret | Purpose |
| --- | --- | --- | --- |
| `ANOMETRICS_ENV` | `local` | no | `local`, `ci` or `cloud`. `cloud` turns on the guard rails below and `Secure` cookies |
| `LOG_LEVEL` | `INFO` | no | Log level (JSON logs) |
| `DATABASE_URL` | local compose URL | **yes** | PostgreSQL URL for the app role. In `cloud` it must be set explicitly (the engine refuses to start on the localhost default). Use `?sslmode=require` for the external host |
| `DATABASE_URL_TEST` | local test URL | no | Tests only |
| `APP_BASE_URL` | `http://localhost:4200` | no | The web origin: CORS allowed origin and the links in emails |
| `JWT_SIGNING_KEY` | dev key in `local`/`ci` | **yes** | Signs access tokens. In `cloud` it is required and must be at least 32 characters, otherwise settings fail to load naming this variable |
| `DISPLAY_TIME_ZONE` | `Asia/Kolkata` | no | Time zone of the times in the stale-data banner |
| `DEMO_PASSWORD` | `demo-password-123` | no | Local and e2e demo users only |

## Email

| Variable | Default | Secret | Purpose |
| --- | --- | --- | --- |
| `MAIL_BACKEND` | `smtp` | no | `smtp`; `memory` and `failing` are for tests only |
| `MAIL_HOST`, `MAIL_PORT`, `MAIL_FROM`, `MAIL_USE_TLS` | mailpit values | no | SMTP server and sender (GitHub repository variables, rendered into the Cloud Run files) |
| `MAIL_USERNAME`, `MAIL_PASSWORD` | empty | **yes** | SMTP login |
| `MAIL_RETRY_BASE_SECONDS` | `2` | no | Retry wait base (tests set `0`) |

## Google Ads

| Variable | Default | Secret | Purpose |
| --- | --- | --- | --- |
| `GOOGLE_ADS_CLIENT_ID`, `GOOGLE_ADS_CLIENT_SECRET`, `GOOGLE_ADS_REFRESH_TOKEN`, `GOOGLE_ADS_LOGIN_CUSTOMER_ID` | none | **yes** | OAuth2 credentials (pipeline job only) |
| `GOOGLE_ADS_USE_PROTO_PLUS` | library default | no | Client library option |
| `ANOMETRICS_GOOGLE_ADS_API_VERSION` | `v26` | no | Pinned API version |
| `ANOMETRICS_GOOGLE_ADS_FAKE` | unset | no | Offline fake script (tests only; refused when `ANOMETRICS_ENV=cloud`) |
| `ANOMETRICS_BACKOFF_BASE_SECONDS` | `2` | no | Retry backoff base (tests set `0`) |

## Cloud job triggers (PR-23)

Used by the admin endpoints when `ANOMETRICS_ENV=cloud` (`CloudRunJobRunner`).

| Variable | Default | Secret | Purpose |
| --- | --- | --- | --- |
| `GCP_PROJECT` | empty | no | Project that holds the pipeline job (required in `cloud` to start a job from the API) |
| `GCP_REGION` | `asia-south1` | no | Region of the pipeline job |
| `CLOUD_RUN_PIPELINE_JOB` | `anometrics-pipeline` | no | Job name |

## Web image

| Variable | Default | Secret | Purpose |
| --- | --- | --- | --- |
| `API_UPSTREAM` | none (required) | no | URL of the API service. `deploy/nginx.conf` proxies `/api/` to it and allows it in the CSP `connect-src` |
| `NGINX_LOCAL_RESOLVERS` | set by the nginx image | no | DNS resolver nginx uses for `API_UPSTREAM` |

## Secrets in Secret Manager

`JWT_SIGNING_KEY`, `DATABASE_URL`, `DATABASE_URL_MIGRATOR` (migrate job only; a role with DDL rights), `MAIL_USERNAME`, `MAIL_PASSWORD`, `GOOGLE_ADS_CLIENT_ID`, `GOOGLE_ADS_CLIENT_SECRET`, `GOOGLE_ADS_REFRESH_TOKEN`, `GOOGLE_ADS_LOGIN_CUSTOMER_ID`. Which service account may read which is set in `deploy/scripts/bootstrap-gcp.sh`.

## GitHub repository variables (not secret)

`GCP_PROJECT_ID`, `GCP_REGION`, `GCP_WORKLOAD_IDENTITY_PROVIDER`, `GCP_DEPLOYER_SERVICE_ACCOUNT`, `MAIL_HOST`, `MAIL_PORT`, `MAIL_FROM`, `MAIL_USE_TLS`. The bootstrap script prints the first four.

# Cost and quotas

Checked on **2026-12-20** against the vendors' own pricing pages (prices change; check again before the first deploy and note the date here). All prices are USD list prices from those pages; Cloud Run and Cloud SQL prices vary by region, and the figures below are the ones the pages show for their first listed (US) regions, so treat them as an upper-bound estimate for `asia-south1`.

## Sources

| What | Page |
| --- | --- |
| Cloud Run | https://cloud.google.com/run/pricing |
| Cloud SQL | https://cloud.google.com/sql/pricing |
| Neon | https://neon.com/pricing |

## Database (OD1)

| Option | Price used | Fits the demo? |
| --- | --- | --- |
| **Neon free plan (chosen)** | $0; 100 CU-hours per project per month; compute scales to zero after 5 minutes idle | Yes: one small project, a daily run and a few page views |
| Neon paid usage | $0.106 per CU-hour, $0.35 per GB-month | Fallback if the free limits are hit |
| Cloud SQL `db-f1-micro` | $0.0105 per hour (about $7.7 for 730 hours) + SSD $0.000232877 per GiB-hour | Works, but always on; not free |

Decision and reasons: [decision log, OD1](../planning/decision-log.md#od1--database-hosting-decide-by-m7).

## Cloud Run (services and jobs)

| Item | Free tier per month (page, us-central1 basis) | Our use |
| --- | --- | --- |
| Services, request-based billing | 180,000 vCPU-seconds, 360,000 GiB-seconds, 2 million requests | API and web, min 0 instances, max 2 |
| Jobs | 240,000 vCPU-seconds, 450,000 GiB-seconds | One run a day, limit 30 minutes (about 1 vCPU x 512 MiB for a few minutes) |

Beyond the free tier the page lists $0.000024 per vCPU-second and $0.0000025 per GiB-second for request-based services; the free tier is applied per billing account, not per project.

**Scale to zero:** both services use `minScale: 0`, so an idle app costs nothing and the first request after idle waits for a cold start. A daily job of at most 30 minutes at 1 vCPU is at most 1,800 vCPU-seconds a day, about 54,000 a month, inside the free 240,000.

## Other services

Artifact Registry (image storage, small), Secret Manager (a handful of secrets and a few accesses a day) and Cloud Scheduler (one job) have small free allowances; at this size they are expected to cost cents at most. Check the billing report after the first week.

## Billing budget

Create a billing budget with email alerts **before the first deploy** (see [deploy/README.md](../../deploy/README.md)). PR-24 adds the monitoring side.

## Google Ads operation budget

The pipeline reads the Google Ads **test account** only (read-only, `SearchStream`), once a day plus manual runs. See [google-ads-integration](../data/google-ads-integration.md) for the quota handling; a quota error stops only that account for the day (PR-21).

## What costs money, and the idle estimate

| Item | Costs money? | Idle monthly estimate |
| --- | --- | --- |
| Cloud Run services (min 0) | Only past the free tier; nothing while idle | $0 |
| Cloud Run jobs (daily pipeline, migrate on deploy) | Only past the free tier | $0 (about 54,000 of 240,000 free vCPU-seconds at the 30-minute maximum) |
| Cloud Scheduler | One job; small free allowance (not re-checked on the pricing page) | $0 to cents |
| Artifact Registry | Storage per GB beyond a small free amount (not re-checked) | Cents; each deploy adds two images, so delete old tags |
| Secret Manager | Per secret version and per access (not re-checked) | Cents (9 secrets) |
| Database, Neon free plan (OD1) | No | $0, until the 100 CU-hours limit is passed |
| Database, if moved to Cloud SQL `db-f1-micro` | Yes, always on | about $8 plus storage |
| Network egress, logging | Small at this size | Cents |

**Expected idle total: about $0 and at most a few cents to about a dollar a month** on the free database. The Scheduler, Artifact Registry and Secret Manager figures come from general knowledge of their free allowances, not from a page checked on 2026-12-20; confirm them in the billing report after the first week. Only the Cloud Run, Cloud SQL and Neon numbers above were read from the pages.

**Settings that keep it near zero:** `minScale: 0` on both services (never set 1 unless cold starts matter), `maxScale: 2`, a single daily job with `taskCount: 1`, `maxRetries: 1` and a 30-minute timeout, request-based CPU billing (the default), the Neon free plan with compute that sleeps after 5 minutes, deleting old images in Artifact Registry, and the billing budget alert set up before the first deploy.

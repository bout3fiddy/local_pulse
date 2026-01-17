# Admin Analytics Production Deployment (Manual Steps)

Scope: deploy **admin analytics** (`apps/admin_platform`) to Cloud Run in production.
This service is gated by Supabase Auth allowlist and does **not** use a cron job. Sync is triggered in the dashboard (auto on login or manual button).

## 1) Prerequisites
- `gcloud` installed and authenticated.
- Docker + `buildx` installed.
- Access to the production GCP project and Secret Manager.
- Supabase production database URL available (stored in Secret Manager).
- Repo checked out at the commit you want to deploy.

## 2) Configure Secrets (Secret Manager)
Ensure these secrets exist in your GCP project (names **exactly** as below):
- `SUPABASE_DATABASE_URL`
- `SUPABASE_URL`
- `SUPABASE_PUBLISHABLE_KEY`
- `SUPABASE_SECRET_KEY`
- `SENTRY_DSN`

Notes:
- Do **not** put secret values in the repo.
- The deploy script references these secrets automatically.

## 3) Apply Database Migrations
Deploying admin analytics requires the analytics rollup tables **and** the sync state table.

Required migrations:
- `supabase/migrations/20260117183000_add_analytics_rollups.sql`
- `supabase/migrations/20260117233000_add_telemetry_sync_state.sql`

Apply them using your usual Supabase migration workflow (CLI or SQL editor).

## 4) Required Environment Variables
Set these **before** running the deploy script:
- `ANALYTICS_ADMIN_ALLOWLIST` (comma-separated emails; **required** in prod)

Optional (Parquet export):
- `ANALYTICS_USE_PARQUET=true`
- `ANALYTICS_PARQUET_BUCKET=<gcs-bucket>`
- `ANALYTICS_PARQUET_PREFIX=analytics`
- `ANALYTICS_PARQUET_LOCAL_DIR=/tmp/localpulse-analytics`

Optional tuning:
- `ANALYTICS_ROLLUP_DAYS_BACK=2`
- `ANALYTICS_TOP_QUERIES_LIMIT=500`
- `ANALYTICS_TOP_POSTERS_LIMIT=200`
- `ANALYTICS_SYNC_EXPORT_DAYS=1`

## 5) Build Base Image (if needed)
If the base image is missing or dependencies changed:
```bash
./deploy/base.sh
```

## 6) Deploy Admin Analytics Service
```bash
./deploy/admin_analytics.sh
```

What it does:
- Builds and pushes the admin analytics image.
- Deploys to Cloud Run with env vars + secrets.
- Uses `deploy/config.sh` for project/region defaults.

## 7) Post‑Deploy Verification
1) Confirm the service is up (Cloud Run console or `gcloud run services describe`).
2) Hit the health endpoint:
   - `GET <service-url>/health`
3) Open the admin UI:
   - `https://admin.localpulse.nl`
4) Log in with an allowlisted email.
5) Sync should auto‑start on login; press **Sync now** to rerun.

## 8) Parquet Export (Optional)
If you enable Parquet export:
- Ensure the admin analytics service account has **write access** to the GCS bucket.
  - Minimum: `roles/storage.objectAdmin` on the analytics bucket.
- Verify Parquet uploads appear under:
  - `gs://<bucket>/<prefix>/...`

## 9) How Sync Works in Prod
- No cron or scheduled job required.
- Sync happens when you log into the dashboard and can be triggered manually.
- The UI shows “Syncing” and keeps the last snapshot until the sync completes.

---

If you want a production checklist that includes other services (frontend/ingestion/enrichment/model), say the word and I’ll add it.

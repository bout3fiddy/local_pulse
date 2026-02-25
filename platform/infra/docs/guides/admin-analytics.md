# Admin Analytics Production Deployment (Manual Steps)

Scope: deploy **admin analytics** (`services/admin-platform`) to Cloud Run in production.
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

External analytics secrets (optional unless enabled):
- `SENTRY_API_TOKEN` (Sentry reliability ingest)
- `GA4_ACCESS_TOKEN` (GA4 Data API ingest)
- `GCP_BILLING_ACCESS_TOKEN` (BigQuery billing ingest)
- `OPENROUTER_PROVISIONING_KEY` (OpenRouter activity ingest)

## 3) Apply Database Migrations
Deploying admin analytics requires the analytics rollup tables **and** the sync state table.

Required migrations:
- `platform/database/supabase/migrations/20260117183000_add_analytics_rollups.sql`
- `platform/database/supabase/migrations/20260117233000_add_telemetry_sync_state.sql`

Apply them using your usual Supabase migration workflow (CLI or SQL editor).

## 4) Required Environment Variables / Secrets
Set one of the following **before** running the deploy script:
- `ANALYTICS_ADMIN_ALLOWLIST` (comma-separated emails; **required** in prod), **or**
- Secret Manager secret `ANALYTICS_ADMIN_ALLOWLIST` (used automatically if env var is not set)

Optional tuning:
- `ANALYTICS_ROLLUP_DAYS_BACK=2`
- `ANALYTICS_TOP_QUERIES_LIMIT=500`
- `ANALYTICS_TOP_POSTERS_LIMIT=200`

External analytics (required to enable Reliability/Costs/Acquisition ingests):
- `SENTRY_ORG_SLUG`
- `SENTRY_PROJECT_SLUG`
- `GA4_PROPERTY_ID`
- `GCP_BILLING_PROJECT_ID`
- `GCP_BILLING_DATASET`
- `GCP_BILLING_TABLE` (set after the BigQuery export table exists)
- `GCP_BILLING_ACCOUNT_ID` (set after export is enabled)
Optional OpenRouter analytics tuning:
- `OPENROUTER_ANALYTICS_DAYS` (max 30, defaults to 30)
Fixed costs (used for cost-type breakdowns):
- `FIXED_COST_CURSOR_BUGBOT_MONTHLY_USD` (defaults to 60)
- `FIXED_COST_OPENAI_CODEX_MONTHLY_EUR` (defaults to 229)
Note: the values above are **plain env vars** that must be set on the
Cloud Run service. They are **not** pulled from Secret Manager by default.
The deploy script will load `.env` from the repo root if present and fail fast
if any required external analytics env vars are missing.
Secrets are only used for tokens/keys (e.g. `SENTRY_API_TOKEN`, `GA4_ACCESS_TOKEN`,
`GCP_BILLING_ACCESS_TOKEN` if you use it, `OPENROUTER_PROVISIONING_KEY`).
If these env vars are missing, external ingests will log warnings and the UI will
show "No data yet" for Reliability/Costs/Acquisition.

## 5) Build Base Image (if needed)
If the base image is missing or dependencies changed:
```bash
./platform/infra/deploy/scripts/base.sh
```

## 6) Deploy Admin Analytics Service
```bash
./platform/infra/deploy/scripts/admin_analytics.sh
```

What it does:
- Builds and pushes the admin analytics image.
- Deploys to Cloud Run with env vars + secrets.
- Uses `platform/infra/deploy/scripts/config.sh` for project/region defaults.

## 7) Domain Mapping & DNS (one‑time or when needed)
```bash
./platform/infra/deploy/scripts/admin_domain.sh
```

What it does:
- Creates the Cloud Run domain mapping **only if missing**.
- Prints the required DNS records for `admin.localpulse.nl`.

If the mapping exists but routes to a different service, re-run with:
```bash
FORCE_UPDATE=1 ./platform/infra/deploy/scripts/admin_domain.sh
```

## 8) Post‑Deploy Verification
1) Confirm the service is up (Cloud Run console or `gcloud run services describe`).
2) Hit the health endpoint:
   - `GET <service-url>/health`
3) Open the admin UI:
   - `https://admin.localpulse.nl`
4) Log in with an allowlisted email.
5) Sync should auto‑start on login; press **Sync now** to rerun.

## 9) How Sync Works in Prod
- No cron or scheduled job required.
- Sync happens when you log into the dashboard and can be triggered manually.
- The UI shows “Syncing” and keeps the last snapshot until the sync completes.

## 10) Troubleshooting: Sync shows no Reliability/Costs data
Use this checklist when the dashboard sync runs but Reliability/Costs stay empty.

### A) Confirm required env vars are set on Cloud Run
- Reliability (Sentry):
  - `SENTRY_ORG_SLUG`
  - `SENTRY_PROJECT_SLUG`
- Costs (FinOps / BigQuery):
  - `GCP_BILLING_PROJECT_ID`
  - `GCP_BILLING_DATASET`
  - `GCP_BILLING_TABLE`
  - `GCP_BILLING_ACCOUNT_ID`
- OpenRouter usage (optional costs detail):
  - `OPENROUTER_PROVISIONING_KEY` (Secret)

### B) Confirm secrets exist and are valid
- `SENTRY_API_TOKEN` must be valid and scoped to the Sentry org/project.
  - If you update the secret, **redeploy** admin‑analytics so the new value is picked up.
- `GA4_ACCESS_TOKEN` is optional; if present it must be valid. If absent, GA4 should use ADC.
- `GCP_BILLING_ACCESS_TOKEN` is optional; if absent, BigQuery should use ADC.

### C) Ensure Cloud Run service account has the right IAM
For `admin-analytics-sa@<PROJECT_ID>.iam.gserviceaccount.com`:
- BigQuery:
  - `roles/bigquery.dataViewer`
  - `roles/bigquery.jobUser`
- Service usage:
  - `roles/serviceusage.serviceUsageConsumer`

Example:
```bash
gcloud projects add-iam-policy-binding <PROJECT_ID> \
  --member="serviceAccount:admin-analytics-sa@<PROJECT_ID>.iam.gserviceaccount.com" \
  --role="roles/bigquery.dataViewer"

gcloud projects add-iam-policy-binding <PROJECT_ID> \
  --member="serviceAccount:admin-analytics-sa@<PROJECT_ID>.iam.gserviceaccount.com" \
  --role="roles/bigquery.jobUser"

gcloud projects add-iam-policy-binding <PROJECT_ID> \
  --member="serviceAccount:admin-analytics-sa@<PROJECT_ID>.iam.gserviceaccount.com" \
  --role="roles/serviceusage.serviceUsageConsumer"
```

### D) Dataset ACLs (billing export datasets often use legacy ACLs)
If the `finops` dataset uses legacy ACLs, you must explicitly add the service account
as a dataset reader.

```bash
DATASET="<PROJECT_ID>:finops"
SA_EMAIL="admin-analytics-sa@<PROJECT_ID>.iam.gserviceaccount.com"

bq show --format=prettyjson "$DATASET" > /tmp/finops_dataset.json

jq --arg sa "$SA_EMAIL" '
  .access = (.access // []) |
  if any(.access[]?; .userByEmail == $sa) then .
  else .access += [{"role":"READER","userByEmail":$sa}] end
' /tmp/finops_dataset.json > /tmp/finops_dataset_updated.json

bq update --source=/tmp/finops_dataset_updated.json "$DATASET"
```

### E) GA4 access
The GA4 property must grant access to the Cloud Run service account used by admin‑analytics.
Add `admin-analytics-sa@<PROJECT_ID>.iam.gserviceaccount.com` as **Analyst** on the GA4 property.

### F) Where to check errors
Cloud Run logs will show the external ingest failures:
- `External ingest failed for sentry: ...`
- `External ingest failed for finops: ...`
- `External ingest failed for ga4: ...`

You can also call:
```
POST /api/analytics/ingest
```
and inspect per‑service row counts.

---

If you want a production checklist that includes other services (frontend/ingestion/enrichment/model), say the word and I’ll add it.

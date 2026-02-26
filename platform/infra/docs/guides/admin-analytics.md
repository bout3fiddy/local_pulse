# Admin Analytics Deployment

Deploy `services/admin-platform` to Cloud Run.

## Prerequisites

- `gcloud` authenticated for target project.
- Docker/buildx available unless `SKIP_BUILD=1`.
- Required secrets exist in Secret Manager:
  - `SUPABASE_DATABASE_URL`
  - `SUPABASE_URL`
  - `SUPABASE_PUBLISHABLE_KEY`
  - `SUPABASE_SECRET_KEY`
  - `SENTRY_DSN`
- External ingest token secrets (optional but recommended):
  - `SENTRY_API_TOKEN`
  - `GA4_ACCESS_TOKEN`
  - `GCP_BILLING_ACCESS_TOKEN`
  - `OPENROUTER_PROVISIONING_KEY`

## Required plain env vars for external ingest

`admin_analytics.sh` fails fast if these are unset:
- `SENTRY_ORG_SLUG`
- `SENTRY_PROJECT_SLUG`
- `GA4_PROPERTY_ID`
- `GCP_BILLING_PROJECT_ID`
- `GCP_BILLING_DATASET`
- `GCP_BILLING_TABLE`
- `GCP_BILLING_ACCOUNT_ID`

Allowlist is required via either:
- env var `ANALYTICS_ADMIN_ALLOWLIST`, or
- Secret Manager secret `ANALYTICS_ADMIN_ALLOWLIST`.

Optional: load env vars from a file with `ADMIN_ANALYTICS_ENV_FILE=<path>`.

## Deploy

```bash
./platform/infra/deploy/scripts/admin_analytics.sh
```

For deploy-only (reuse existing image):

```bash
SKIP_BUILD=1 ./platform/infra/deploy/scripts/admin_analytics.sh
```

## Domain mapping

Domain mappings are OpenTofu-managed.

```bash
./platform/infra/scripts/tf.sh <prod|staging> apply
```

## Verify

1. `gcloud run services describe <admin-service> --project <id> --region <region>`
2. `curl -fsS <service-url>/health`
3. Open admin UI and run sync from dashboard.

## Notes

- No cron job is required for admin analytics sync.
- Fixed-cost env vars are optional:
  - `FIXED_COST_CURSOR_BUGBOT_MONTHLY_USD`
  - `FIXED_COST_OPENAI_CODEX_MONTHLY_EUR`

# Legacy Infrastructure Guide (Archived)

Last updated: 2026-01-07

> This guide is historical. Use `platform/infra/README.md` + `platform/infra/docs/release.md` for current workflows.
> Terraform is now the source of truth for infra shape; imperative infra scripts are deprecated.

## Overview
- Deployment target: Google Cloud Run (managed)
- Container registry: Artifact Registry (Docker, europe-west1)
- Services: frontend, admin analytics, ingestion API, enrichment worker, model service
- Secrets: Google Secret Manager (per-service)
- Storage: Google Cloud Storage bucket for posters; Supabase storage bucket name configured
- Database: Supabase (external) referenced via secrets
- Messaging: Pub/Sub appears in IAM roles and environment config (see Messaging section)
- Routing: Frontend calls ingestion via `/ingestion/*` and requires path-based routing (see Routing section)

## Central Configuration
All deploy scripts source `platform/infra/deploy/scripts/config.sh`.

Defaults:
- PROJECT_ID: localpulse-469114
- REGION: europe-west1
- REGISTRY: europe-west1-docker.pkg.dev/${PROJECT_ID}/localpulse
- BASE_IMAGE: ${REGISTRY}/base:python-3.14
- SITE_URL: https://localpulse.nl
- GCS_BUCKET_NAME: localpulse-posters
- SUPABASE_STORAGE_BUCKET: posters
- STORAGE_DIR: /app/storage/posters
- Model service settings: SSCD_THRESHOLD=0.90, TOP_N_SIMILAR=5, MODEL_NAME=mobilenet_v3_large, EMBEDDING_DIM=960

Service accounts (per-service, with fallback to default compute SA if missing):
- frontend-sa@${PROJECT_ID}.iam.gserviceaccount.com
- admin-analytics-sa@${PROJECT_ID}.iam.gserviceaccount.com
- ingestion-sa@${PROJECT_ID}.iam.gserviceaccount.com
- enrichment-sa@${PROJECT_ID}.iam.gserviceaccount.com
- model-service-sa@${PROJECT_ID}.iam.gserviceaccount.com

## Deployment Process (GCP / Cloud Run)
1) Authenticate and select project/region.
2) Enable required APIs (once per project):
   - `gcloud services enable run.googleapis.com artifactregistry.googleapis.com secretmanager.googleapis.com pubsub.googleapis.com iamcredentials.googleapis.com`
2) Ensure Artifact Registry repo exists:
   - Repo: `localpulse` (format: Docker, location: `europe-west1`)
3) (Optional, first time) Run `platform/infra/deploy/scripts/setup-service-accounts.sh` to create service accounts and IAM bindings.
4) Build and push the shared base image when shared dependencies change:
   - `platform/infra/deploy/scripts/base.sh`
   - Required before the **first** deploy of frontend/ingestion/enrichment if the base image does not exist yet.
5) Ensure required secrets exist in Secret Manager (see Secrets section). **SENTRY_DSN is mandatory** for all services.
6) Run `platform/infra/deploy/scripts/preflight.sh` to verify required secrets and service accounts (or use the unified script below).
7) Deploy core services with the unified script (`platform/infra/deploy/scripts/gcp.sh` covers frontend/ingestion/enrichment/model/base):
   - `./platform/infra/deploy/scripts/gcp.sh --all`
   - `./platform/infra/deploy/scripts/gcp.sh --frontend`
   - `./platform/infra/deploy/scripts/gcp.sh --ingestion`
   - `./platform/infra/deploy/scripts/gcp.sh --enrichment`
   - `./platform/infra/deploy/scripts/gcp.sh --model-service`
   - `./platform/infra/deploy/scripts/gcp.sh --base`
8) Deploy admin analytics separately:
   - `./platform/infra/deploy/scripts/admin_analytics.sh`
9) (If needed) Ensure the admin domain mapping + DNS records:
   - `./platform/infra/deploy/scripts/admin_domain.sh`
10) If Pub/Sub is enabled, configure the push subscription to call the enrichment service `/pubsub-push` endpoint and set the required Pub/Sub auth env vars (see Messaging section).
    - `platform/infra/deploy/scripts/enrichment.sh` now runs `platform/infra/deploy/scripts/setup-pubsub.sh` by default (set `SKIP_PUBSUB_SETUP=1` to skip).

## Deploy Script Behavior (Automations)
- **Artifact Registry cleanup policy:** every deploy checks for a cleanup policy and sets one if missing (via `platform/infra/deploy/scripts/cleanup-artifacts.sh`).
- **Service account actAs:** deploy scripts attempt to grant the active gcloud user `roles/iam.serviceAccountUser` on the service account used by the deploy. If your user lacks IAM admin permissions, this step logs a warning and you must grant it manually.
- **Docker cleanup:** deploy scripts prune only images labeled `localpulse.deploy=true` on exit (success or failure) to prevent disk bloat without touching unrelated containers/images.
- **gcloud config access (macOS):** if gcloud cannot write to `~/.config/gcloud` (permission error), run deploy commands with `CLOUDSDK_CONFIG=/tmp/gcloud` or grant Full Disk Access to your terminal.
  - If you use `CLOUDSDK_CONFIG=/tmp/gcloud`, you must authenticate **in that config**:
    - `CLOUDSDK_CONFIG=/tmp/gcloud gcloud auth login`
    - `CLOUDSDK_CONFIG=/tmp/gcloud gcloud config set account <your-email>`
    - `CLOUDSDK_CONFIG=/tmp/gcloud gcloud config set project localpulse-469114`

## Images
### Base Image
- Dockerfile: `platform/infra/deploy/dockerfiles/Dockerfile.base`
- Build script: `platform/infra/deploy/scripts/base.sh`
- Tag: ${REGISTRY}/base:python-3.14
- Purpose: shared Python 3.14 image with common libs for frontend/ingestion/enrichment

### Service Images
- Frontend: `platform/infra/deploy/dockerfiles/Dockerfile.frontend` (inherits base)
- Admin analytics: `platform/infra/deploy/dockerfiles/Dockerfile.admin_analytics` (inherits base)
- Ingestion: `platform/infra/deploy/dockerfiles/Dockerfile.ingestion` (inherits base)
- Enrichment: `platform/infra/deploy/dockerfiles/Dockerfile.enrichment` (inherits base)
- Model service: `platform/infra/deploy/dockerfiles/Dockerfile.model_service` (separate multi-stage build with ML deps)

All service images are built with `docker buildx --platform linux/amd64`, labeled `localpulse.deploy=true` (configurable via `DOCKER_DEPLOY_LABEL`), and pushed to Artifact Registry.

## Cloud Run Services
### Frontend
- Deploy script: `platform/infra/deploy/scripts/frontend.sh`
- Service name: frontend
- Auth: public (`--allow-unauthenticated`)
- Resources: 1 vCPU, 512Mi, concurrency 80
- Scaling: min 1, max 10
- Env vars: SITE_URL, GCP_PROJECT_ID
- Secrets:
  - SUPABASE_DATABASE_URL
  - SUPABASE_URL
  - SUPABASE_PUBLISHABLE_KEY
  - SUPABASE_SECRET_KEY
  - SENTRY_DSN
- Notes: Authentication is enforced at the application level (frontend gating); Cloud Run ingress is public by design here.

### Admin Analytics
- Deploy script: `platform/infra/deploy/scripts/admin_analytics.sh`
- Service name: admin-analytics
- Auth: public (`--allow-unauthenticated`), gated by Supabase Auth allowlist
- Resources: 1 vCPU, 512Mi, concurrency 50
- Scaling: min 0, max 5
- Env vars:
  - ADMIN_ANALYTICS_DIST_DIR
  - ANALYTICS_TIMEZONE
  - ANALYTICS_ADMIN_ALLOWLIST
  - FIXED_COST_CURSOR_BUGBOT_MONTHLY_USD
  - FIXED_COST_OPENAI_CODEX_MONTHLY_EUR
- Secrets:
  - SUPABASE_DATABASE_URL
  - SUPABASE_URL
  - SUPABASE_PUBLISHABLE_KEY
  - SUPABASE_SECRET_KEY
  - SENTRY_DSN

### Ingestion API
- Deploy script: `platform/infra/deploy/scripts/ingestion.sh`
- Service name: ingestion-api
- Auth: public (`--allow-unauthenticated`)
- Resources: 1 vCPU, 512Mi, timeout 300s, cpu-boost
- Scaling: min 0, max 10
- Env vars:
  - SUPABASE_STORAGE_BUCKET
  - GCP_PROJECT_ID
  - ENRICHMENT_TOPIC=poster-enrichment
  - SSCD_THRESHOLD
- Secrets:
  - SUPABASE_DATABASE_URL
  - SUPABASE_URL
  - SUPABASE_SECRET_KEY
  - OPENROUTER_API_KEY
  - MODEL_SERVICE_URL
  - SENTRY_DSN

### Enrichment Worker
- Deploy script: `platform/infra/deploy/scripts/enrichment.sh`
- Service name: enrichment-worker
- Auth: internal only (`--no-allow-unauthenticated`)
- Resources: 2 vCPU, 4Gi, timeout 3600s
- Scaling: min 0, max 1
- Env vars:
  - GCS_BUCKET_NAME
  - STORAGE_DIR
  - GCP_PROJECT_ID
- Secrets:
  - SUPABASE_DATABASE_URL
  - BATCH_SIZE
  - OPENROUTER_API_KEY
  - GOOGLE_PLACES_API_KEY
  - SPOTIFY_CLIENT_ID
  - SPOTIFY_CLIENT_SECRET
  - SOUNDCLOUD_CLIENT_ID
  - SOUNDCLOUD_CLIENT_SECRET
  - TEXT_MODEL
  - SCRAPER_MODEL
  - MULTIMODAL_MODEL (or legacy alias VISION_MODEL)
  - SENTRY_DSN
  - PUBSUB_SERVICE_ACCOUNT_EMAIL (set by `platform/infra/deploy/scripts/setup-pubsub.sh`)
  - PUBSUB_AUDIENCE (set by `platform/infra/deploy/scripts/setup-pubsub.sh`)

### Model Service
- Deploy script: `platform/infra/deploy/scripts/model_service.sh`
- Service name: model-service
- Auth: internal only (`--no-allow-unauthenticated`)
- Resources: 2 vCPU, 2Gi, timeout 60s, cpu-boost
- Scaling: min 0, max 5
- Env vars:
  - SSCD_THRESHOLD
  - TOP_N_SIMILAR
  - MODEL_NAME
  - EMBEDDING_DIM
  - GCP_PROJECT_ID
- Secrets:
  - SUPABASE_DATABASE_URL
  - SENTRY_DSN

## Secrets and Environment Variables
Required secrets in Secret Manager (by service):
- Frontend: SUPABASE_DATABASE_URL, SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY, SUPABASE_SECRET_KEY, SENTRY_DSN
- Admin analytics: SUPABASE_DATABASE_URL, SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY, SUPABASE_SECRET_KEY, SENTRY_DSN
- Ingestion: SUPABASE_DATABASE_URL, SUPABASE_URL, SUPABASE_SECRET_KEY, OPENROUTER_API_KEY, MODEL_SERVICE_URL, SENTRY_DSN
- Enrichment: SUPABASE_DATABASE_URL, BATCH_SIZE, OPENROUTER_API_KEY, GOOGLE_PLACES_API_KEY, SPOTIFY_CLIENT_ID, SPOTIFY_CLIENT_SECRET, SOUNDCLOUD_CLIENT_ID, SOUNDCLOUD_CLIENT_SECRET, TEXT_MODEL, SCRAPER_MODEL, MULTIMODAL_MODEL (or legacy alias VISION_MODEL), SENTRY_DSN
- Model service: SUPABASE_DATABASE_URL, SENTRY_DSN

Optional feature secrets: None (all enrichment providers and model selectors are required in prod)

Environment variables set via deploy scripts:
- SITE_URL, GCP_PROJECT_ID (frontend)
- SUPABASE_STORAGE_BUCKET, GCP_PROJECT_ID, ENRICHMENT_TOPIC, SSCD_THRESHOLD (ingestion)
- GCS_BUCKET_NAME, STORAGE_DIR, GCP_PROJECT_ID (enrichment)
- SSCD_THRESHOLD, TOP_N_SIMILAR, MODEL_NAME, EMBEDDING_DIM, GCP_PROJECT_ID (model service)

Note: **GCP_PROJECT_ID must be set in Cloud Run** for Secret Manager access via the shared settings loader.

## Routing / Ingestion Proxy (Required)
The frontend calls the ingestion API using a relative path:
- `/ingestion/api/v1/upload`

This **requires** a path-based routing layer in production so that:
- `https://localpulse.nl/ingestion/*` routes to the ingestion service
- All other paths route to the frontend service

Cloud Run deploy scripts do **not** configure this routing. Set it up via:
- Cloud Load Balancer with URL map rules, **or**
- Cloud Run domain mappings + path routing via an external proxy.
Cloud Run domain mappings alone do not support path-based routing.

## Load Balancer & DNS (Required for /ingestion/*)
The repo includes an idempotent script to create the HTTPS load balancer and URL map rules:
- Script: `platform/infra/deploy/scripts/create-lb.sh`
- Creates: serverless NEGs, backend services, URL map, managed cert, static IP, HTTPS proxy, forwarding rule.

Run (macOS-safe config):
```
CLOUDSDK_CONFIG=/tmp/gcloud ./platform/infra/deploy/scripts/create-lb.sh
```

After running:
1) Update Porkbun A records for `localpulse.nl` and `www.localpulse.nl` to the **Load balancer IP** printed by the script.
2) Wait for the managed cert to become ACTIVE:
```
CLOUDSDK_CONFIG=/tmp/gcloud gcloud compute ssl-certificates list --global \
  --format="table(name,managed.status,managed.domainStatus)"
```

## Routing Verification
Expected routing results:
```
curl -i https://localpulse.nl/ingestion/api/v1/health
curl -I https://localpulse.nl/
```
- Ingestion health should return **200** JSON.
- Frontend root should return **200** HTML.

If `/ingestion/*` returns **404**, the URL map is routing but not rewriting the path. The ingestion service expects `/api/v1/*`, so you must either:
- add a URL rewrite that strips the `/ingestion` prefix (advanced URL map import), or
- update the ingestion app to accept the `/ingestion` prefix.

Additional environment variables required for Pub/Sub push auth (enrichment service):
- PUBSUB_SERVICE_ACCOUNT_EMAIL: service account email configured on the Pub/Sub push subscription
- PUBSUB_AUDIENCE: Cloud Run URL for the enrichment service (expected JWT audience)

Local-only Pub/Sub settings (do not use in prod):
- PUBSUB_EMULATOR_HOST
- SKIP_PUBSUB_AUTH (only valid when emulator host is set)

## Preflight Script
`platform/infra/deploy/scripts/preflight.sh` can be scoped to a service:
- `platform/infra/deploy/scripts/preflight.sh --frontend`
- `platform/infra/deploy/scripts/preflight.sh --ingestion`
- `platform/infra/deploy/scripts/preflight.sh --enrichment`
- `platform/infra/deploy/scripts/preflight.sh --model-service`
- `platform/infra/deploy/scripts/preflight.sh --all` (default)

The deploy scripts call preflight automatically unless `SKIP_PREFLIGHT=1` is set.

## Artifact Registry Cleanup (7-day Retention)
Goal: keep only the last 7 days of image versions in Artifact Registry to control storage growth.

Recommended approach:
1) Create a cleanup policy file (JSON array). Example `policy.json`:
```
[
  {
    "name": "delete-older-than-7d",
    "action": { "type": "Delete" },
    "condition": {
      "tagState": "any",
      "olderThan": "7d"
    }
  }
]
```

## CI / GitHub Actions (Non-Interactive Deploy)
For automated deployments from CI (e.g., GitHub Actions), the agent needs:

Required tooling:
- gcloud SDK
- docker (with buildx)

Required IAM roles (minimum viable):
- roles/run.admin (deploy Cloud Run)
- roles/iam.serviceAccountUser (act as deployer)
- roles/artifactregistry.writer (push images)
- roles/secretmanager.secretAccessor (read secrets for deploy)

Auth options:
1) Workload Identity Federation (recommended for GitHub Actions)
2) Service account JSON key (least preferred; rotate if used)

CI setup outline:
1) Authenticate to GCP.
2) Configure Docker for Artifact Registry:
   - `gcloud auth configure-docker europe-west1-docker.pkg.dev`
3) Run:
   - `./platform/infra/deploy/scripts/gcp.sh --all`
4) Deploy admin analytics separately (if needed):
   - `./platform/infra/deploy/scripts/admin_analytics.sh`

Note: The deploy scripts use Secret Manager references and do not expose secret values. Ensure the CI service account has Secret Manager access.

2) Dry-run to see what would be deleted:
```
gcloud artifacts repositories set-cleanup-policies localpulse \
  --project=localpulse-469114 \
  --location=europe-west1 \
  --policy=policy.json \
  --dry-run
```

3) Apply the cleanup policy:
```
gcloud artifacts repositories set-cleanup-policies localpulse \
  --project=localpulse-469114 \
  --location=europe-west1 \
  --policy=policy.json \
  --no-dry-run
```

4) Verify active policies:
```
gcloud artifacts repositories list-cleanup-policies localpulse \
  --project=localpulse-469114 \
  --location=europe-west1
```

Optional: keep release/prod tags indefinitely (keep policy overrides delete policy):
```
[
  {
    "name": "keep-release-tags",
    "action": { "type": "Keep" },
    "condition": {
      "tagState": "tagged",
      "tagPrefixes": ["release-", "prod-"]
    }
  },
  {
    "name": "delete-older-than-7d",
    "action": { "type": "Delete" },
    "condition": {
      "tagState": "any",
      "olderThan": "7d"
    }
  }
]
```

### One-Time Cleanup (Fresh Start)
If you want to reclaim space immediately (not just over time), you have two options:

Option A: Delete the repository and recreate it (fastest if nothing is deployed).
```
gcloud artifacts repositories delete localpulse \
  --project=localpulse-469114 \
  --location=europe-west1

gcloud artifacts repositories create localpulse \
  --project=localpulse-469114 \
  --location=europe-west1 \
  --repository-format=docker \
  --description="Local Pulse Docker images"
```

Option B: Delete specific images by digest.
1) List images:
```
gcloud artifacts docker images list europe-west1-docker.pkg.dev/localpulse-469114/localpulse
```
2) Delete a digest (and its tags):
```
gcloud artifacts docker images delete \
  europe-west1-docker.pkg.dev/localpulse-469114/localpulse/<image>@sha256:<digest> \
  --delete-tags
```

Use Option A if you have no running services and want a clean slate. Use Option B if you need to keep a subset of images.

Helper script:
- `platform/infra/deploy/scripts/cleanup-artifacts.sh` applies the default 7-day policy (with optional keep release/prod prefixes). Set `DRY_RUN=1` to preview.
Deploy scripts call this automatically when no cleanup policy exists.

## IAM and Service Accounts
`platform/infra/deploy/scripts/setup-service-accounts.sh`:
- Creates per-service accounts.
- Grants minimal roles:
  - Secret Manager access for all services.
  - Storage object creator for ingestion.
  - Storage object viewer for enrichment.
  - Pub/Sub publisher for ingestion.
- Adds Cloud Run invoker bindings so ingestion can call model-service and enrichment.

`platform/infra/deploy/scripts/config.sh` includes helper functions that fall back to the default compute service account if dedicated accounts do not exist yet.
Deploy scripts also attempt to grant the active gcloud user `roles/iam.serviceAccountUser` on the service account used for the deployment.

## Storage
- GCS bucket: ${GCS_BUCKET_NAME} (posters)
- Local storage path: /app/storage/posters
- Enrichment also creates /app/storage/posters/accepted
- Supabase storage bucket name configured via SUPABASE_STORAGE_BUCKET

## Fresh-Start Notes
- Cloud SQL has been removed; Supabase is the only SQL database.
- Artifact Registry is the source of truth for images; Container Registry (gcr.io) is legacy and should be retired or ignored.

## Messaging
- Pub/Sub appears to be part of the pipeline:
  - Ingestion is granted `roles/pubsub.publisher`.
  - ENRICHMENT_TOPIC is set to `poster-enrichment` in the ingestion env vars.
  - Enrichment image includes `google-cloud-pubsub` dependency.
  - Enrichment `/pubsub-push` endpoint requires PUBSUB_SERVICE_ACCOUNT_EMAIL and PUBSUB_AUDIENCE.

## Pub/Sub Provisioning (Required if async enrichment is enabled)
Minimum setup:
1) Create topic: `poster-enrichment`
2) Create push subscription targeting:
   - URL: `https://<enrichment-service-url>/pubsub-push`
   - Authentication: OIDC, service account = the Pub/Sub push service account
3) Set environment variables on enrichment:
   - PUBSUB_SERVICE_ACCOUNT_EMAIL (the service account used by the push subscription)
   - PUBSUB_AUDIENCE (the enrichment service URL)

If Pub/Sub is not configured, ingestion falls back to synchronous enrichment.

Example commands:
```
gcloud pubsub topics create poster-enrichment --project=localpulse-469114

gcloud pubsub subscriptions create poster-enrichment-push \
  --topic=poster-enrichment \
  --push-endpoint="https://<enrichment-service-url>/pubsub-push" \
  --push-auth-service-account=<pubsub-push-sa>@localpulse-469114.iam.gserviceaccount.com \
  --push-auth-token-audience="https://<enrichment-service-url>" \
  --project=localpulse-469114
```

Automated script:
- `platform/infra/deploy/scripts/setup-pubsub.sh` (idempotent; creates topic/subscription/service account and sets enrichment env vars).
- If you use `CLOUDSDK_CONFIG=/tmp/gcloud`, authenticate in that config first (see Deploy Script Behavior section).

Troubleshooting:
- If `platform/infra/deploy/scripts/setup-pubsub.sh` fails with `Service account ... does not exist` right after creation, it is usually **IAM propagation delay**. Re-run:
  - `gcloud run services add-iam-policy-binding enrichment-worker --region=europe-west1 --project=localpulse-469114 --member="serviceAccount:pubsub-push-sa@localpulse-469114.iam.gserviceaccount.com" --role="roles/run.invoker"`

## Deployment Logs
- Historical logs stored in `platform/infra/deploy/logs/`.

## Cost Snapshot (User-Provided, Idle Month)
The following figures are based on the user's most recent GCP bill for an idle month and exclude a Gemini API misconfiguration charge.

GCP line items (EUR):
- Cloud Run: 14.91
- Networking: 13.12
- Artifact Registry: 9.39
- Cloud SQL: 8.22
- Secret Manager: 1.36
- Compute Engine: 0.23
- Cloud Storage: 0.01

GCP subtotal (excluding Gemini): 47.24 EUR

Supabase:
- Supabase Pro (SQL DB): 25 EUR/month (user-reported)

Combined baseline (GCP + Supabase): 72.24 EUR/month

Notes:
- Only frontend is configured with min instances 1 in deploy scripts; other services use min 0.
- Artifact Registry cost likely correlates with stored image layers.
- Cloud SQL appears billed despite Supabase being used for SQL; if Cloud SQL is unused, it is a cost-reduction target.

## Cost Reduction Levers (Current GCP Setup)
These are minimal-change levers aligned with the existing deployment model:
- Remove unused Cloud SQL (if Supabase is the only SQL database in use).
- Prune Artifact Registry images to reduce storage costs.
- Verify Networking line items (ingress/egress) to understand whether costs are tied to external traffic or cross-service calls.

## Current Deployment Decisions
- Stay on GCP / Cloud Run for now (no Railway migration).
- Frontend remains at min instances = 1 to avoid cold starts.
- Ingestion, enrichment, and model service remain at min instances = 0 (scale to zero).
- If/when a low-latency photo-to-match flow is required, consider raising min instances for ingestion and/or model service.

## Future Consideration: "Shazam" Poster Matching
Planned product vertical: users take a photo of a poster in the wild and get a match from the poster database.

Infra implications to revisit when this goes live:
- Latency sensitivity: likely requires warm ingestion + model services (min instances > 0).
- API path: photo upload → ingestion → model service → immediate match response.
- Capacity sizing: GPU not currently assumed; if accuracy or latency needs increase, model service sizing may change.

## Railway Migration Notes (High-Level)
Based on the current architecture, a Railway migration would need to account for:
- Multiple always-on services (frontend, ingestion, enrichment, model) unless services can sleep without outbound traffic.
- A message broker replacement for Pub/Sub (e.g., a managed broker on Railway or an external service).
- GCS bucket dependency for poster storage (either keep GCS or migrate to another object store).
- Supabase remains the SQL database unless explicitly migrated.

If cost is the priority, the current GCP setup can likely be optimized below the Railway baseline by removing idle resources and minimizing always-on instances.

# Local Pulse - Event Poster Analysis Platform

A cloud-native platform for event poster ingestion, AI-powered analysis, entity extraction, and multi-source enrichment. Upload poster images and they automatically appear on your website with full event details, artist information, venue data, and more.

## Architecture

### System Overview

Local Pulse uses a multi-stage pipeline architecture with clear separation between Python backend services and a TypeScript frontend SPA:

```
                                    Python Ecosystem
    +------------------------------------------------------------------+
    |                                                                  |
    |   +---------------+     +---------------+     +---------------+  |
    |   |   Ingestion   |---->|    Model      |---->|  Enrichment   |  |
    |   |   Service     |     |   Service     |     |   Service     |  |
    |   | (FastAPI)     |     | (ML/Embed)    |     | (FastAPI)     |  |
    |   +---------------+     +---------------+     +---------------+  |
    |          |                                           |           |
    |          v                                           v           |
    |   +--------------------------------------------------+          |
    |   |              Supabase PostgreSQL                 |          |
    |   +--------------------------------------------------+          |
    |                              |                                   |
    |   +---------------+          |                                   |
    |   |   Frontend    |<---------+                                   |
    |   |   API         |                                              |
    |   | (FastAPI)     |                                              |
    |   +-------+-------+                                              |
    |           |                                                      |
    +-----------|----------------------------------------------------- +
                | JSON API
                v
    +-------------------+
    |   Frontend SPA    |
    |   (SolidJS/TS)    |
    +-------------------+
```

### Services

**Ingestion Service** (`apps/ingestion`)
- SSCD deduplication with visual similarity detection
- Poster storage to GCS
- Triggers downstream enrichment

**Model Service** (`apps/model_service`)
- ML embedding extraction using MobileNetV3 Large
- Separated for independent scaling
- Endpoints: `/embed`, `/health`

**Enrichment Service** (`apps/enrichment`)
- Website scraping from provided URLs
- Smart query generation with context
- Multi-provider API enrichment (Spotify, Google Places, Google KG)
- LLM-based relevance filtering and consolidation

**Frontend** (`apps/frontend`)
- **Backend**: FastAPI serving JSON APIs
- **Frontend**: SolidJS Single Page Application (TypeScript)
- **Styling**: Tailwind CSS v4
- **Auth**: Supabase Auth with Google OAuth
- **Build**: Vite for development and production bundling

### Why Python + TypeScript?

The architecture deliberately uses:
- **Python** for all backend services - shares types/utilities with ML pipelines in enrichment and model_service
- **TypeScript/SolidJS** for the browser - reactive UI, client-side routing, optimal UX

The split happens at the browser boundary. Server-side stays Python (shared ecosystem), client-side stays TypeScript.

### Key Features

- **Vision Analysis**: AI-powered poster theme, style, and atmosphere detection
- **Entity Extraction**: Automatic identification of performers, venues, events, organizers
- **Spotify Integration**: Music metadata (popularity, followers, genres, discography)
- **SoundCloud Integration**: Artist metadata (followers, tracks, playlists, embeds)
- **Google Places**: Venue enrichment (address, phone, ratings, hours)
- **Google Knowledge Graph**: Structured entity information with relationships
- **Social Media Discovery**: Automatic detection of Instagram, Facebook, Twitter, TikTok
- **Security**: All credentials in Google Secret Manager
- **Deduplication**: SSCD embeddings for visual similarity detection (95%+ threshold)

## Quick Start

### Prerequisites

- Python 3.11+
- uv for dependency management (`pip install uv` or `brew install uv`)
- Google Cloud SDK (`gcloud`) configured
- Access to Local Pulse GCP project (`localpulse-469114`)

### Installation

```bash
# Clone the repository
git clone <repository-url>
cd local_pulse

# Install dependencies
uv sync

# Set up environment variables
cp env.local.example .env
# Edit .env and add your API keys (see Environment Variables section)
```

### Environment Variables

Create a `.env` file in the project root (copy from `env.local.example`):

```bash
# ==============================================================================
# SUPABASE CONFIGURATION (REQUIRED)
# ==============================================================================
# Get these from Supabase Dashboard > Settings > API

# Supabase project URL
SUPABASE_URL=https://your-project-id.supabase.co

# Anon/public key (safe for frontend)
SUPABASE_PUBLISHABLE_KEY=your-supabase-anon-key-here

# Service role key (backend only, bypasses RLS)
SUPABASE_SECRET_KEY=your-supabase-service-role-key-here

# Database connection string - get from Dashboard > Settings > Database
# Use "Transaction pooler" URI (port 6543) for serverless compatibility
SUPABASE_DATABASE_URL=postgresql://postgres.your-project-id:password@aws-0-region.pooler.supabase.com:6543/postgres

# ==============================================================================
# APPLICATION CONFIGURATION
# ==============================================================================

# Site URL for event links
SITE_URL=http://localhost:8000

# Ingestion API URL (use localhost for local dev)
INGESTION_API_URL=http://localhost:8001

# ==============================================================================
# API Keys (required for enrichment)
# ==============================================================================
OPENROUTER_API_KEY=your_openrouter_key
GOOGLE_PLACES_API_KEY=your_google_places_key
GOOGLE_CSE_API_KEY=your_google_cse_key
GOOGLE_CSE_ID=your_cse_id
GOOGLE_KG_API_KEY=your_google_kg_key
SPOTIFY_CLIENT_ID=your_spotify_client_id
SPOTIFY_CLIENT_SECRET=your_spotify_client_secret
SOUNDCLOUD_CLIENT_ID=your_soundcloud_client_id
SOUNDCLOUD_CLIENT_SECRET=your_soundcloud_client_secret

# AI Models
# Multimodal/vision model for poster analysis
MULTIMODAL_MODEL=google/gemini-2.5-flash-lite-preview-06-17
# Text model for synthesis and compilation
TEXT_MODEL=google/gemini-3-flash-preview

# ==============================================================================
# STORAGE
# ==============================================================================
# Cloud Storage (for production)
GCS_BUCKET_NAME=localpulse-posters

# Local storage directory (fallback if GCS not configured)
POSTER_STORAGE_DIR=storage/posters
```

**Note:** The frontend uses Supabase for both database and authentication. Make sure to configure all Supabase variables before running the frontend.

## Usage Guide

### Pipeline Overview

```
Image Upload (API)
        |
        v
+---------------------------+
|  Stage 1: Ingestion       |  SSCD deduplication
|  (Cloud Run)              |  Store in GCS, save to DB
|  Status: pending          |
+------------+--------------+
             |
             v
+---------------------------+
|  Stage 2: Model Service   |  ML embedding extraction
|  (Cloud Run)              |  MobileNetV3 Large
+------------+--------------+
             |
             v
+---------------------------+
|  Stage 3: Enrichment      |  Website scrape, smart queries
|  (Cloud Run)              |  Multi-provider APIs, LLM consolidation
|  Status: enriched         |
+------------+--------------+
             |
             v
+---------------------------+
|  Frontend                 |  Reads enriched events
|  (Cloud Run)              |  SolidJS SPA with FastAPI backend
+---------------------------+
```

**Processing Time**: ~60 seconds from upload to website

### Deduplication Behavior

- **Duplicate images**: Detected via SSCD visual similarity (95%+ threshold), not reprocessed
- **Non-posters**: Filtered out during processing
- **Multiple events on one poster**: All events extracted separately

### Testing Cloud Pipeline from Local Machine

Send a poster to the production Cloud Run services and retrieve enriched results:

```bash
# Test with specific image
python scripts/run_cloud_pipeline_end_to_end.py images/your_poster.jpg

# Test with random image from images/ folder
python scripts/run_cloud_pipeline_end_to_end.py
```

This script:

1. Uploads poster to Ingestion API (Cloud Run)
2. Triggers Enrichment Worker (Cloud Run)
3. Polls database until enrichment completes
4. Fetches and displays enriched JSON
5. Saves output to `outputs/` directory

### Running Complete Local Pipeline

Run the entire pipeline locally (requires local PostgreSQL):

```bash
# Test with specific image
python scripts/run_local_pipeline_end_to_end.py images/your_poster.jpg

# Test with random image
python scripts/run_local_pipeline_end_to_end.py
```

### Compiling Enriched Data from Database

Fetch enriched poster data from Cloud SQL and save as JSON:

```bash
# Get latest enriched poster
python scripts/compile_enriched_json.py --latest --tcp-host 104.155.57.169 --output outputs/result.json

# Get specific poster by ID
python scripts/compile_enriched_json.py --poster-id <uuid> --tcp-host 104.155.57.169 --output outputs/result.json

# Get poster by file path
python scripts/compile_enriched_json.py --file-path "gs://bucket/path" --tcp-host 104.155.57.169
```

### Database Setup

#### Local PostgreSQL

```bash
# Set up local database and run migrations
python scripts/setup_local_db.py

# Validate setup
python scripts/validate_setup.py
```

## Deployment

### Prerequisites

- Docker installed and running
- Google Cloud SDK authenticated
- Access to target GCP project (prod or staging)
- Terraform state configured for environment in `infra/environments/<env>/backend.hcl`

### Deployment Model (DevEx)

- `infra/scripts/` is the operator entrypoint layer:
  - `infra/scripts/tf.sh` for Terraform (`init/plan/apply/output`)
  - `infra/scripts/release.sh` for end-to-end release orchestration
  - `infra/scripts/export_runtime_config.sh` for runtime config discovery
- `infra/deploy/scripts/` is the runtime deployment implementation layer:
  - build/push/deploy for specific services (`frontend.sh`, `ingestion.sh`, etc.)
  - multi-service wrapper (`gcp.sh`) and preflight checks (`preflight.sh`)
- In short: Terraform defines platform shape; deploy scripts roll out revisions.

### Recommended CLI Flow (Terraform + Release)

Use the infra wrapper scripts as the primary operator interface:

```bash
# 1) Validate infrastructure config
./infra/scripts/tf.sh prod plan

# 2) Run release flow (Terraform apply + deploy)
./infra/scripts/release.sh --environment prod
```

For staged rollout (recommended):

```bash
./infra/scripts/release.sh \
  --environment prod \
  --no-traffic \
  --promote-latest
```

More detailed operator docs live in:
- `infra/README.md`
- `infra/docs/release.md`
- `infra/docs/guides/`

### Typical Workflows

#### Full release (all services + Terraform)

```bash
./infra/scripts/release.sh \
  --environment prod \
  --image-tag "$(git rev-parse --short HEAD)" \
  --secret-version-default prod \
  --no-traffic \
  --promote-latest
```

#### App-only release (skip Terraform)

```bash
./infra/scripts/release.sh \
  --environment prod \
  --skip-terraform \
  --image-tag "$(git rev-parse --short HEAD)"
```

If service accounts are prefixed differently from service names, add:

```bash
./infra/scripts/release.sh --environment staging --service-prefix staging- --service-account-prefix staging-
```

Current repo staging defaults already set `service_name_prefix = "staging-"`, `service_account_prefix = "staging-"`, and `enable_admin_analytics = false` in `infra/environments/staging/terraform.tfvars`.

For the default staging flow (shared prod DB), use:

```bash
./infra/scripts/staging_release.sh --image-tag "$(git rev-parse --short HEAD)"
```

For non-persistent Supabase-backed staging, use:

```bash
./infra/scripts/staging_preview_release.sh --image-tag "$(git rev-parse --short HEAD)"
```

This script creates/reuses a Supabase preview branch, runs `supabase db push`, pins staging secret versions, applies Terraform, and deploys staging services.

After staging sign-off, promote the same image tag to prod (no rebuild) and tear staging down:

```bash
./infra/scripts/promote_preview_release.sh
```

#### Frontend-only release

```bash
PROJECT_ID=<project> REGION=<region> IMAGE_TAG="$(git rev-parse --short HEAD)" CLOUD_RUN_NO_TRAFFIC=1 \
  ./infra/deploy/scripts/frontend.sh

gcloud run services update-traffic frontend \
  --project <project> \
  --region <region> \
  --to-latest
```

If needed, rollback frontend by routing traffic back to a previous revision:

```bash
gcloud run services update-traffic frontend \
  --project <project> \
  --region <region> \
  --to-revisions <previous-revision>=100
```

### Variable Discovery From Live Services

To bootstrap Terraform variables from currently deployed Cloud Run services:

```bash
./infra/scripts/export_runtime_config.sh --environment prod
```

Generated files:
- `infra/generated/prod/runtime-config.json`
- `infra/generated/prod/terraform.discovered.auto.tfvars.json`

### Variables and Secrets

- Non-secret config is stored in `infra/environments/<env>/terraform.tfvars`.
- Secret payloads are stored in Google Secret Manager.
- Terraform manages secret references and IAM access, not secret payload values.
- Use discovered output as a starting point, then copy reviewed values into `terraform.tfvars`.

### First-Time Environment Setup (Manual)

1. Create `infra/environments/<env>/backend.hcl` from `backend.hcl.example`.
2. For environments without committed vars, create `terraform.tfvars` from `terraform.tfvars.example` and populate project/domain/service naming values.
3. For staging in this repo, start from committed `infra/environments/staging/terraform.tfvars` and adjust as needed.
4. Ensure required secret payloads exist in Secret Manager for that environment.
5. Run `./infra/scripts/tf.sh <env> init`, `plan`, and `apply`.
6. Run DB migrations before app rollout.

### Per-Service Deploy Scripts

Per-service scripts live in `infra/deploy/scripts/` and are used by `infra/scripts/release.sh`.
Examples:

```bash
bash infra/deploy/scripts/ingestion.sh
bash infra/deploy/scripts/enrichment.sh
bash infra/deploy/scripts/gcp.sh --all
```

Terraform-owned infra mutation scripts are legacy-only and guarded (require `ALLOW_IMPERATIVE_INFRA=1`):
- `infra/deploy/scripts/create-lb.sh`
- `infra/deploy/scripts/setup-pubsub.sh`
- `infra/deploy/scripts/setup-service-accounts.sh`
- `infra/deploy/scripts/admin_domain.sh`

### Security

All sensitive credentials are stored in Google Secret Manager:

- `DATABASE_URL`: Supabase PostgreSQL connection string
- `SUPABASE_URL`: Supabase project URL
- `SUPABASE_SECRET_KEY`: Supabase service role key
- `OPENROUTER_API_KEY`: OpenRouter API key
- `GOOGLE_PLACES_API_KEY`: Google Places API key
- `GOOGLE_CSE_API_KEY`: Google Custom Search API key
- `GOOGLE_CSE_ID`: Custom Search Engine ID
- `GOOGLE_KG_API_KEY`: Google Knowledge Graph API key
- `SPOTIFY_CLIENT_ID`: Spotify client ID
- `SPOTIFY_CLIENT_SECRET`: Spotify client secret
- `SOUNDCLOUD_CLIENT_ID`: SoundCloud client ID
- `SOUNDCLOUD_CLIENT_SECRET`: SoundCloud client secret
- `TEXT_MODEL`: Text model for synthesis and compilation
- `MULTIMODAL_MODEL`: Vision model for poster analysis

Services automatically fetch secrets on startup using Google Secret Manager.

## API Endpoints

### Ingestion Service

**POST** `/api/v1/ingest`

- Upload poster image (multipart/form-data)
- Returns: Acceptance status, poster ID, processing time

**GET** `/api/v1/health`

- Health check endpoint

### Model Service

**POST** `/embed`

- Extract embedding from poster image
- Find similar posters in database
- Returns: Embedding vector, similar poster IDs

**GET** `/health`

- Health check endpoint

### Enrichment Service

**POST** `/process`

- Trigger enrichment for pending posters
- Returns: Number processed, success/failure stats

**GET** `/health`

- Health check endpoint

**POST** `/admin/update-statuses`

- Admin endpoint to update poster statuses

## Development

## Frontend

### Architecture

The frontend uses a decoupled architecture:

- **Backend**: FastAPI (Python) serving JSON APIs on port 8000
- **Frontend**: SolidJS SPA (TypeScript) with Vite dev server on port 3000
- **Styling**: Tailwind CSS v4
- **Build**: Vite compiles TypeScript and bundles for production

In development, Vite proxies `/api/*` requests to FastAPI. In production, both are deployed together.

### Running the Frontend Locally

**Prerequisites:**

- Bun 1.3+
- Python 3.11+
- Google Cloud SDK authenticated (`gcloud auth application-default login`)
- Supabase environment variables configured in `.env`

**Start the backend (FastAPI):**

```bash
cd apps/frontend
./start.sh
```

This launches the FastAPI API server on port 8000.

**Start the frontend (SolidJS SPA):**

```bash
cd apps/frontend
bun install
bun run dev
```

This launches Vite dev server on port 3000 with hot module replacement.

**Access the application:**

- Frontend SPA: http://localhost:3000
- API endpoints: http://localhost:8000/api/*
- Health check: http://localhost:8000/health

### Frontend Features

- Poster images from Supabase Storage
- Reactive UI with SolidJS signals and stores
- Client-side routing with lazy-loaded pages
- Spotify embeds when available
- SoundCloud embeds when available
- Venue details with location data
- Atmosphere and genre tags
- Responsive design (mobile, tablet, desktop)
- Supabase Auth with Google OAuth
- Like/unlike functionality for authenticated users

### Authentication

The frontend uses Supabase Auth:

- **Google OAuth**: Users sign in with their Google account
- **JWT Tokens**: Managed by Supabase SDK on the client
- **Protected Routes**: Like/unlike endpoints require authentication
- **Session Management**: Automatic token refresh and persistence

Configure Supabase in your `.env` file (see Environment Variables section).

### Running Tests

```bash
# Run all tests
uv run pytest

# Run specific test file
uv run pytest tests/test_ingestion.py -v

# Run with coverage
uv run pytest --cov=apps tests/
```

### Code Quality

The project follows strict code quality standards:

- **Type Hints**: Comprehensive type annotations throughout
- **Documentation**: Extensive Epytext docstring format
- **Error Handling**: No silent exceptions - all errors logged and raised
- **Logging**: Rich logging for debugging and monitoring
- **Testing**: Extensive unit and integration tests
- **Security**: No hardcoded credentials, all secrets in Secret Manager

### Architecture Principles

- **Functional Design**: Pure functions over complex OOP patterns
- **Single Responsibility**: Each component has one clear purpose
- **Fail-Fast**: Errors crash loudly for immediate detection
- **Comprehensive Logging**: Detailed logging at every step
- **Cloud-Native**: Designed for serverless deployment on GCP

## Project Structure

```
local_pulse/
├── apps/
│   ├── ingestion/              # Ingestion Service (Cloud Run)
│   │   ├── main.py             # FastAPI application entry point
│   │   ├── api/                # Web layer (routes, models, dependencies)
│   │   ├── core/               # Business logic (pipeline, database, storage)
│   │   └── extractors/         # Stage 1 helpers
│   │
│   ├── model_service/          # ML Embedding Service (Cloud Run)
│   │   ├── main.py             # FastAPI entry point
│   │   └── extractors/         # MobileNetV3 embedding extraction
│   │
│   ├── enrichment/             # Enrichment Service (Cloud Run)
│   │   ├── main.py             # FastAPI service entry point
│   │   ├── api.py              # HTTP endpoints
│   │   ├── config.py           # Configuration management
│   │   ├── secrets.py          # Secret Manager integration
│   │   ├── core/               # OpenRouter LLM client
│   │   ├── enrichment/         # Smart search, consolidation
│   │   ├── extractors/         # Spotify, Google Places, Google CSE
│   │   ├── scrapers/           # Website scraping and synthesis
│   │   └── utils/              # Cost tracking, Rich UI utilities
│   │
│   ├── frontend/               # Frontend Application
│   │   ├── main.py             # FastAPI backend (JSON APIs)
│   │   ├── database.py         # Database connection and queries
│   │   ├── services/           # Business logic (event, city, date services)
│   │   ├── repositories/       # Data access layer
│   │   ├── api/                # API routes (auth, edit)
│   │   ├── validators/         # Input validation
│   │   │
│   │   ├── src/                # SolidJS SPA (TypeScript)
│   │   │   ├── index.tsx       # SPA entry point
│   │   │   ├── App.tsx         # Router and layout
│   │   │   ├── components/     # Reusable UI components
│   │   │   ├── pages/          # Page components (Landing, Timeline, About)
│   │   │   ├── stores/         # State management (auth, toast)
│   │   │   ├── hooks/          # Custom hooks (useFilters, useImageLoader)
│   │   │   ├── lib/            # API client, Supabase, pulse-script
│   │   │   ├── types/          # TypeScript type definitions
│   │   │   └── utils/          # Utility functions
│   │   │
│   │   ├── public/             # Static assets (fonts)
│   │   ├── index.html          # SPA HTML shell
│   │   ├── vite.config.ts      # Vite build configuration
│   │   ├── package.json        # JavaScript dependencies
│   │   └── tailwind.config.js  # Tailwind CSS configuration
│   │
│   └── shared/                 # Shared utilities across services
│       ├── entity_types.py     # Common entity type definitions
│       ├── auth.py             # Authentication utilities
│       ├── html_sanitizer.py   # Security utilities
│       └── sentry_config.py    # Error tracking configuration
│
├── infra/                      # Terraform + deployment assets
│   ├── environments/           # Env roots (prod/staging)
│   ├── modules/                # Terraform reusable modules
│   ├── stacks/                 # App composition stack
│   ├── scripts/                # Infra/release orchestration scripts
│   ├── deploy/                 # Runtime deployment implementation
│   │   ├── dockerfiles/        # Service Dockerfiles
│   │   ├── scripts/            # Deployment scripts
│   └── docs/                   # Infra documentation + runbooks
│       ├── guides/             # Operator guides and checklists
│       └── archive/            # Historical notes kept for reference
│
├── migrations/                 # Database schema migrations
├── scripts/                    # Utility scripts
├── tests/                      # Test suite
├── outputs/                    # Generated JSON outputs
└── storage/                    # Local poster storage
```

## Database Schema

### `posters` table

- Core poster metadata
- Processing status (pending_enrichment, enriched, failed)
- Vision analysis results
- SSCD embeddings for deduplication

### `entities` table

- Extracted entities (performers, venues, organizers)
- Confidence scores
- Enrichment data from multiple providers
- Social media profiles

### `events` table

- Event information
- Schedule, location, performers
- Pricing information

## Cost Optimization

- **Vision Models**: Uses cost-effective Gemini Flash Lite
- **Deduplication**: SSCD prevents duplicate processing
- **Batch Processing**: Worker processes in configurable batches
- **Smart Enrichment**: Only enriches high-confidence entities

## Monitoring

### Check Service Status

```bash
# Ingestion Service
curl https://ingestion-api-940133235587.europe-west1.run.app/api/v1/health

# Model Service
curl https://model-service-940133235587.europe-west1.run.app/health

# Enrichment Service
curl https://enrichment-worker-940133235587.europe-west1.run.app/health

# Frontend
curl https://frontend-940133235587.europe-west1.run.app/health
```

### View Logs

```bash
# Ingestion Service logs
gcloud logging read "resource.type=cloud_run_revision AND resource.labels.service_name=ingestion-api" --project=localpulse-469114 --limit=50

# Model Service logs
gcloud logging read "resource.type=cloud_run_revision AND resource.labels.service_name=model-service" --project=localpulse-469114 --limit=50

# Enrichment Service logs
gcloud logging read "resource.type=cloud_run_revision AND resource.labels.service_name=enrichment-worker" --project=localpulse-469114 --limit=50

# Frontend logs
gcloud logging read "resource.type=cloud_run_revision AND resource.labels.service_name=frontend" --project=localpulse-469114 --limit=50
```

### Database Queries

```bash
# Quick stats
gcloud sql connect de-onderbuik-db --user=postgres --project=localpulse-469114

# Then run:
SELECT status, COUNT(*) FROM posters GROUP BY status;
```

## Troubleshooting

### Ingestion Issues

#### Image upload fails

1. **Check ingestion service health**:

   ```bash
   curl https://ingestion-api-940133235587.europe-west1.run.app/api/v1/health
   ```

2. **Check ingestion logs**:

   ```bash
   gcloud logging read "resource.labels.service_name=ingestion-api" \
     --project=localpulse-469114 --limit=20
   ```

3. **Common causes**:
   - Database connection issue
   - Image too large (>20MB)
   - GCS storage permissions

### Enrichment Issues

#### **Image ingested but never appears on website**

This means enrichment hasn't run or failed.

1. **Check poster status in database**:

   ```bash
   # Connect to database
   gcloud sql connect de-onderbuik-db --user=postgres --project=localpulse-469114

   # Query latest poster
   SELECT poster_id, created_at, processing_date, enriched_at
   FROM posters
   ORDER BY created_at DESC
   LIMIT 5;
   ```

   If `processing_date` is NULL → enrichment never ran
   If `enriched_at` is NULL → enrichment failed

2. **Manually trigger enrichment**:

   ```bash
   curl -X POST "https://enrichment-worker-940133235587.europe-west1.run.app/process" \
     -H "Authorization: Bearer $(gcloud auth print-identity-token)" \
     -H "Content-Type: application/json"
   ```

3. **Check enrichment logs**:

   ```bash
   gcloud logging read "resource.labels.service_name=enrichment-worker" \
     --project=localpulse-469114 --limit=20
   ```

   Look for: "Enrichment complete"

4. **Common causes**:
   - API keys expired (Spotify, Google Places, etc.)
   - Vision model errors
   - Database connection issues
   - OCR failures (acceptable, events still created)

#### **Enrichment triggered but HTTP trigger fails**

Check ingestion logs for:

```
⚠️  Enrichment HTTP trigger failed: 403
```

**Fix**: Grant enrichment worker invoker permissions:

```bash
gcloud run services add-iam-policy-binding enrichment-worker \
  --region=europe-west1 \
  --member="serviceAccount:940133235587-compute@developer.gserviceaccount.com" \
  --role="roles/run.invoker" \
  --project=localpulse-469114
```

### Frontend Issues

#### **Frontend shows no events**

1. **Check database has enriched posters**:

   ```sql
   SELECT COUNT(*) FROM posters WHERE enriched_at IS NOT NULL;
   ```

   If 0 → No enriched posters yet

2. **Check frontend query**:
   The frontend only shows posters with `enriched_at IS NOT NULL`
3. **Verify GCS signed URLs work**:
   Frontend generates signed URLs for poster images
   Check console for CORS or permission errors

4. **Restart frontend**:
   ```bash
   # Stop current frontend (Ctrl+C)
   bash apps/frontend/start.sh
   ```

### Duplicate Detection Issues

#### **Same image keeps getting accepted**

This shouldn't happen - SSCD embeddings are very accurate.

1. **Check SSCD embeddings exist**:

   ```sql
   SELECT poster_id, sscd_embedding IS NOT NULL as has_embedding
   FROM posters
   ORDER BY created_at DESC
   LIMIT 10;
   ```

2. **Manually check similarity**:
   Use the deduplication checker in code

3. **To force duplicate re-ingestion**:
   Delete the old poster:
   ```sql
   DELETE FROM entities WHERE poster_id = 'uuid-here';
   DELETE FROM events WHERE poster_id = 'uuid-here';
   DELETE FROM posters WHERE poster_id = 'uuid-here';
   ```

### Database Connection Issues

```bash
# Check Cloud SQL is running
gcloud sql instances describe de-onderbuik-db --project=localpulse-469114

# Test connection
gcloud sql connect de-onderbuik-db --user=postgres --project=localpulse-469114

# Verify credentials in Secret Manager
gcloud secrets versions access latest --secret=DATABASE_URL --project=localpulse-469114
```

### Deployment Failures

```bash
# Check recent logs for errors
gcloud logging read "resource.type=cloud_run_revision" \
  --project=localpulse-469114 --limit=100

# Verify secrets are accessible
gcloud secrets list --project=localpulse-469114

# Check service account permissions
gcloud projects get-iam-policy localpulse-469114 \
  --flatten="bindings[].members" \
  --filter="bindings.members:940133235587-compute@developer.gserviceaccount.com"
```

### Getting Help

If you're still stuck:

1. **Collect logs from all services**:

   ```bash
   mkdir -p debug_logs
   gcloud logging read "resource.labels.service_name=ingestion-api" \
     --limit=50 > debug_logs/ingestion.log
   gcloud logging read "resource.labels.service_name=model-service" \
     --limit=50 > debug_logs/model.log
   gcloud logging read "resource.labels.service_name=enrichment-worker" \
     --limit=50 > debug_logs/enrichment.log
   gcloud logging read "resource.labels.service_name=frontend" \
     --limit=50 > debug_logs/frontend.log
   ```

2. **Check service status**:

   ```bash
   curl https://ingestion-api-940133235587.europe-west1.run.app/api/v1/health
   curl https://model-service-940133235587.europe-west1.run.app/health
   curl https://enrichment-worker-940133235587.europe-west1.run.app/health
   curl https://frontend-940133235587.europe-west1.run.app/health
   ```

3. **Database state**:
   ```sql
   SELECT processing_date IS NOT NULL as processed,
          enriched_at IS NOT NULL as enriched,
          COUNT(*)
   FROM posters
   GROUP BY processed, enriched;
   ```

## Contributing

1. Follow coding standards in project rules
2. Write comprehensive tests for new features
3. Update documentation for API changes
4. Ensure no hardcoded credentials
5. Test both locally and in cloud before merging

## License

MIT License - see LICENSE file for details.

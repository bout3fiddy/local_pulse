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
- QR code decoding for event URLs
- Poster storage to GCS
- Triggers downstream enrichment

**Model Service** (`apps/model_service`)
- ML embedding extraction using MobileNetV3 Large
- Separated for independent scaling
- Endpoints: `/embed`, `/health`

**Enrichment Service** (`apps/enrichment`)
- Website scraping from QR codes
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
|  Stage 1: Ingestion       |  SSCD deduplication, QR decode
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
- Access to `localpulse-469114` project

### Deploy Ingestion Service

The ingestion API handles poster deduplication and storage. It also triggers the enrichment worker via HTTP.

#### Deploy

```bash
# Build and deploy
bash deploy/ingestion.sh
```

This configures:

- **ENRICHMENT_WORKER_URL**: For automatic enrichment triggering
- **GCS_BUCKET_NAME**: Cloud Storage bucket for poster images
- **DATABASE_URL**: From Secret Manager

#### Verify Deployment

```bash
# Check health
curl https://ingestion-api-940133235587.europe-west1.run.app/api/v1/health | jq .

# Expected output:
# {
#   "status": "healthy",
#   "database_connected": true
# }
```

#### Test

```bash
# Send a test image via API
curl -X POST https://ingestion-api-940133235587.europe-west1.run.app/api/v1/ingest \
  -F "file=@images/sample_poster.jpg"

# Expected output:
# {
#   "accepted": true,
#   "is_event_poster": true,
#   "poster_id": "uuid-here",
#   "processing_time": 5.2
# }
```

**How It Works:**

1. Receives image upload (multipart/form-data)
2. Saves to temporary file
3. **Step 1**: Extracts SSCD embedding for deduplication
4. **Step 2**: Checks for visual duplicates in database (95%+ similarity)
5. **Step 3**: Stores poster in Cloud Storage
6. **Step 4**: Saves metadata + embedding to database (status: pending_enrichment)
7. **Step 5**: **Triggers enrichment worker**
   - **Production**: Publishes to Pub/Sub topic `poster-enrichment`
   - **Local Mode**: Calls enrichment worker directly via HTTP POST
8. Returns acceptance status

**Automatic Enrichment Trigger:**

- **Production**: Uses Cloud Pub/Sub for async message delivery
- **Local Mode**: Uses HTTP POST to enrichment worker endpoint
- Fire-and-forget (doesn't wait for enrichment to complete)
- Returns response to user immediately

Service URL: `https://ingestion-api-940133235587.europe-west1.run.app`

### Deploy Enrichment Worker

```bash
# Build and deploy
bash deploy/enrichment.sh
```

Service URL: `https://enrichment-worker-940133235587.europe-west1.run.app`

### Deploy All Services (Parallel)

Deploy all services (ingestion, frontend, enrichment) in parallel:

```bash
bash deploy/all.sh
```

This script:
- Runs all three deployments concurrently
- Captures logs for each service in `deploy/logs/`
- Provides a summary of success/failure for each service
- Exits with error code if any deployment fails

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
│   │   └── extractors/         # SSCD deduplication, QR decoding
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
├── deploy/                     # Docker and deployment scripts
│   ├── Dockerfile.ingestion    # Ingestion service container
│   ├── Dockerfile.enrichment   # Enrichment service container
│   ├── Dockerfile.model_service # Model service container
│   ├── Dockerfile.frontend     # Frontend container
│   ├── ingestion.sh            # Ingestion deployment script
│   ├── enrichment.sh           # Enrichment deployment script
│   ├── model_service.sh        # Model service deployment script
│   └── frontend.sh             # Frontend deployment script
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

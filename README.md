# Local Pulse - Event Poster Analysis Platform

A cloud-native platform for event poster ingestion, AI-powered analysis, entity extraction, and multi-source enrichment. Upload poster images and they automatically appear on your website with full event details, artist information, venue data, and more.

## Architecture

### System Overview

Local Pulse runs as a three-service Railway deployment backed by Railway Postgres and Cloudflare R2:

```
   +-------------------+      +----------------------+
   |     frontend      |----->|   Railway Postgres   |
   | public runtime    |      | schema + job queue   |
   | ingestion + MCP   |      +----------------------+
   +---------+---------+                 ^
             |                           |
             v                           |
   +-------------------+      +----------------------+
   | SolidJS SPA       |      |  enrichment-worker   |
   | served by FastAPI |      | private HTTP API     |
   +-------------------+      +----------------------+
                                         ^
                                         |
                              +----------------------+
                              |     queue-worker     |
                              | startup migrations + |
                              | Postgres poll loop   |
                              +----------------------+

   Object storage: Cloudflare R2
   Auth: WorkOS
```

### Services

**Frontend** (`services/public-runtime`, `src/local_pulse/public_runtime`)
- Public FastAPI runtime serving the SolidJS SPA and unified APIs
- Hosts ingestion endpoints, MCP endpoints, and public runtime routes
- Verifies schema head on startup before serving traffic

**Enrichment Worker API** (`services/enrichment-worker`, `src/local_pulse/enrichment_worker`)
- Private FastAPI service for enqueue and worker-health endpoints
- Shares the enrichment image with the queue worker
- Verifies schema head on startup before serving traffic

**Queue Worker** (`src/local_pulse/enrichment_worker/queue_consumer.py`)
- Dedicated background process that polls Postgres for enrichment jobs
- Applies startup migrations before it begins job processing
- Uses the same Docker image as `enrichment-worker` with a different start command

### Why Python + TypeScript?

The architecture deliberately uses:
- **Python** for all backend services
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
- **Security**: All credentials managed via environment variables
- **Deduplication**: Metadata-first SQL matching + hash matching before enrichment

## Quick Start

### Prerequisites

- Python 3.11+
- uv for dependency management (`pip install uv` or `brew install uv`)

### Installation

```bash
# Clone the repository
git clone <repository-url>
cd local_pulse

# Install dependencies
uv sync

# Set up environment variables
cp .env.example .env
# Edit .env and add your API keys (see Environment Variables section)
```

### Environment Variables

Create a `.env` file in the project root (copy from `.env.example`).

```bash
OPENROUTER_API_KEY=your_openrouter_key
GOOGLE_PLACES_API_KEY=your_google_places_key
SPOTIFY_CLIENT_ID=your_spotify_client_id
SPOTIFY_CLIENT_SECRET=your_spotify_client_secret
SOUNDCLOUD_CLIENT_ID=your_soundcloud_client_id
SOUNDCLOUD_CLIENT_SECRET=your_soundcloud_client_secret

# Optional local overrides when not using docker-compose managed services
DATABASE_URL=postgresql://localhost:5432/local_pulse
SITE_URL=http://localhost:8080
```

Production-only values such as `DATABASE_URL`, `R2_*`, `WORKOS_*`, and `SENTRY_DSN` are set in Railway, not committed to the repo.

## Usage Guide

### Pipeline Overview

```
Image Upload (API)
        |
        v
+---------------------------+
|  Stage 1: Ingestion       |  Structured dedupe + hash dedupe
|  (Railway)                |  Store poster media in Cloudflare R2, save metadata to DB
|  Status: pending          |
+------------+--------------+
             |
             v
+---------------------------+
|  Stage 2: Enrichment      |  Website scrape, smart queries
|  (Railway)                |  Multi-provider APIs, LLM consolidation
|  Status: enriched         |
+------------+--------------+
             |
             v
+---------------------------+
|  Frontend                 |  Reads enriched events
|  (Railway)                |  SolidJS SPA with FastAPI backend
+---------------------------+
```

**Processing Time**: ~60 seconds from upload to website

### Deduplication Behavior

- **Duplicate images/events**: Detected via structured metadata + hash matching before enrichment
- **Non-posters**: Filtered out during processing
- **Multiple events on one poster**: All events extracted separately

### Running Complete Local Pipeline

Run the entire pipeline locally (requires local PostgreSQL):

```bash
# Test with specific image
python scripts/run_local_pipeline_end_to_end.py images/your_poster.jpg

# Test with random image
python scripts/run_local_pipeline_end_to_end.py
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

Production runs on Railway with three services:

- `queue-worker`: startup migrations and Postgres queue polling
- `enrichment-worker`: private HTTP API
- `frontend`: public runtime and SPA

Dockerfiles live in `platform/infra/deploy/dockerfiles/`. `railway.toml` owns shared checked-in defaults only. Per-service Dockerfile paths, watch patterns, start commands, domains, and HTTP health checks are managed on Railway and should be changed with Railway CLI.

### Canonical Release Path

Deploy from the repo root with Railway CLI. Roll out services in this order so migrations land before HTTP services start:

```bash
railway up --service queue-worker --detach -m "<summary>"
railway up --service enrichment-worker --detach -m "<summary>"
railway up --service frontend --detach -m "<summary>"
```

`queue-worker` is the only service that runs startup migrations and other DDL on startup. `frontend` and `enrichment-worker` fail fast if the database schema does not match the repo migration head.

### Live Config Management

```bash
# Inspect live service config
railway environment config --json

# Update per-service config
railway environment edit --service-config frontend build.dockerfilePath platform/infra/deploy/dockerfiles/Dockerfile.frontend
railway environment edit --service-config enrichment-worker build.dockerfilePath platform/infra/deploy/dockerfiles/Dockerfile.enrichment
railway environment edit --service-config queue-worker deploy.startCommand "python -m local_pulse.enrichment_worker.queue_consumer"

# Manage secrets
railway variable list --service <service> --json
railway variable set KEY=value --service <service>
```

### Validation and Rollback

Validate a release after each deploy:

- `railway service status --all --json`
- `railway logs --service queue-worker --lines 200 --json`
- `railway logs --service enrichment-worker --lines 200 --json`
- `railway logs --service frontend --lines 200 --json`
- `curl https://localpulse.nl/health`

Rollback is service-scoped:

```bash
railway deployment list --service <service> --limit 10 --json
railway redeploy --service <service> --yes
```

### Security

All sensitive credentials are configured as environment variables in Railway:

- `DATABASE_URL`: Railway Postgres connection string
- `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET_NAME`, `R2_PUBLIC_URL`
- `WORKOS_API_KEY`, `WORKOS_CLIENT_ID`, `WORKOS_COOKIE_PASSWORD`, `WORKOS_REDIRECT_URI`
- `OPENROUTER_API_KEY`: OpenRouter API key
- `GOOGLE_PLACES_API_KEY`: Google Places API key
- `SPOTIFY_CLIENT_ID` / `SPOTIFY_CLIENT_SECRET`
- `SOUNDCLOUD_CLIENT_ID` / `SOUNDCLOUD_CLIENT_SECRET`
- `SENTRY_DSN`

## API Endpoints

### Ingestion Service

**POST** `/api/v1/ingest`

- Upload poster image (multipart/form-data)
- Returns: Acceptance status, poster ID, processing time

**GET** `/api/v1/health`

- Health check endpoint

### Enrichment Service

**POST** `/process`

- Trigger enrichment for pending posters
- Returns: Number processed, success/failure stats

**GET** `/health`

- Health check endpoint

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
- Docker Desktop (for local Postgres + MinIO)
- Optional API keys in `.env` such as `OPENROUTER_API_KEY`

**Start the full local web stack:**

```bash
./scripts/local/start.sh
```

This script starts:

- local Postgres on `localhost:55432` by default
- local MinIO on `localhost:9000`
- queue worker for startup migrations and Postgres job polling
- FastAPI API on `localhost:8000`
- ingestion API on `localhost:8001`
- MCP API on `localhost:8004`
- Vite dev server on `localhost:3000`

If `55432` is already in use, the script will automatically try `55433` and `55434`. You can also override the database port explicitly with `LOCAL_POSTGRES_PORT=<port> ./scripts/local/start.sh`.

**Access the application:**

- Frontend SPA: http://localhost:3000
- API endpoints: http://localhost:8000/api/*
- Health check: http://localhost:8000/health

To stop the app processes, press `Ctrl+C`. To stop local infra too, run:

```bash
docker compose down
```

### Frontend Features

- Poster images from Cloudflare R2
- Reactive UI with SolidJS signals and stores
- Client-side routing with lazy-loaded pages
- Spotify embeds when available
- SoundCloud embeds when available
- Venue details with location data
- Atmosphere and genre tags
- Responsive design (mobile, tablet, desktop)
- WorkOS-backed auth flows
- Like/unlike functionality for authenticated users

### Authentication

The frontend uses WorkOS-backed auth:

- **Hosted sign-in**: Users are redirected through WorkOS AuthKit
- **JWT Tokens**: Verified by the backend against WorkOS
- **Protected Routes**: Like/unlike endpoints require authentication
- **Session Management**: Backend-managed refresh and cookie/session handling

Configure WorkOS-related values in Railway for production and in `.env` only when needed for local integration work.

### Running Tests

```bash
# Run all tests
uv run pytest

# Run specific test file
uv run pytest tests/test_ingestion.py -v

# Run with coverage
uv run pytest --cov=src/local_pulse tests/
```

### Code Quality

The project follows strict code quality standards:

- **Type Hints**: Comprehensive type annotations throughout
- **Documentation**: Extensive Epytext docstring format
- **Error Handling**: No silent exceptions - all errors logged and raised
- **Logging**: Rich logging for debugging and monitoring
- **Testing**: Extensive unit and integration tests
- **Security**: No hardcoded credentials, all secrets in environment variables

### Architecture Principles

- **Functional Design**: Pure functions over complex OOP patterns
- **Single Responsibility**: Each component has one clear purpose
- **Fail-Fast**: Errors crash loudly for immediate detection
- **Comprehensive Logging**: Detailed logging at every step
- **Cloud-Native**: Designed for containerized deployment on Railway

## Project Structure

```
local_pulse/
├── services/public-runtime/                 # SolidJS app + runtime package metadata
├── services/enrichment-worker/              # Enrichment service package metadata
├── src/local_pulse/public_runtime/          # Unified frontend/public runtime backend
├── src/local_pulse/enrichment_worker/       # Enrichment API + queue-consumer entrypoints
├── src/local_pulse/ingestion/               # Poster ingestion pipeline
├── src/local_pulse/mcp/                     # MCP endpoints and tool handlers
├── src/local_pulse/shared/                  # Shared DB/auth/storage/runtime utilities
├── libs/web/design-system/                  # Shared fonts and cross-app styles
├── platform/database/postgres/migrations/   # Canonical SQL migrations
├── platform/infra/deploy/dockerfiles/       # Railway build images
├── scripts/                                 # Utility scripts
├── tests/                                   # Test suite
└── storage/                                 # Local poster storage
```

## Database Schema

### `posters` table

- Core poster metadata
- Processing status (pending_enrichment, enriched, failed)
- Vision analysis results
- Structured dedupe hints + content hash for deduplication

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
- **Deduplication**: Structured SQL matching + hash checks prevent redundant processing
- **Batch Processing**: Worker processes in configurable batches
- **Smart Enrichment**: Only enriches high-confidence entities

## Monitoring

Use Railway CLI for routine inspection and the Railway dashboard for visual history:

- `railway service status --all --json`
- `railway logs --service queue-worker --lines 200 --json`
- `railway logs --service enrichment-worker --lines 200 --json`
- `railway logs --service frontend --lines 200 --json`

## Contributing

1. Follow coding standards in project rules
2. Write comprehensive tests for new features
3. Update documentation for API changes
4. Ensure no hardcoded credentials
5. Test both locally and in cloud before merging

## License

MIT License - see LICENSE file for details.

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

**Ingestion Service** (`src/local_pulse/ingestion`)
- Structured deduplication (title/venue/date/location/URLs + hash)
- Poster storage to Supabase Storage
- Triggers downstream enrichment

**Enrichment Service** (`services/enrichment-worker`)
- Website scraping from provided URLs
- Smart query generation with context
- Multi-provider API enrichment (Spotify, Google Places, Google KG)
- LLM-based relevance filtering and consolidation

**Frontend** (`services/public-runtime`)
- **Backend**: FastAPI serving JSON APIs
- **Frontend**: SolidJS Single Page Application (TypeScript)
- **Styling**: Tailwind CSS v4
- **Auth**: Supabase Auth with Google OAuth
- **Build**: Vite for development and production bundling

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
# Local storage directory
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
|  Stage 1: Ingestion       |  Structured dedupe + hash dedupe
|  (Railway)                |  Store in Supabase Storage, save to DB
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

Production runs on Railway. Dockerfiles live in `platform/infra/deploy/dockerfiles/`.
Environment variables and secrets are managed through the Railway dashboard.

### Security

All sensitive credentials are configured as environment variables in Railway:

- `SUPABASE_DATABASE_URL`: Supabase PostgreSQL connection string
- `SUPABASE_URL`: Supabase project URL
- `SUPABASE_SECRET_KEY`: Supabase service role key
- `OPENROUTER_API_KEY`: OpenRouter API key
- `GOOGLE_PLACES_API_KEY`: Google Places API key
- `SPOTIFY_CLIENT_ID` / `SPOTIFY_CLIENT_SECRET`
- `SOUNDCLOUD_CLIENT_ID` / `SOUNDCLOUD_CLIENT_SECRET`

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
- Supabase environment variables configured in `.env`

**Start the backend (FastAPI):**

```bash
cd services/public-runtime
./start.sh
```

This launches the FastAPI API server on port 8000.

**Start the frontend (SolidJS SPA):**

```bash
cd services/public-runtime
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
├── apps/
│   ├── ingestion/              # Ingestion Service
│   │   ├── main.py             # FastAPI application entry point
│   │   ├── api/                # Web layer (routes, models, dependencies)
│   │   ├── core/               # Business logic (pipeline, database, storage)
│   │   └── extractors/         # Stage 1 helpers
│   │
│   ├── enrichment/             # Enrichment Service
│   │   ├── main.py             # FastAPI service entry point
│   │   ├── api.py              # HTTP endpoints
│   │   ├── config.py           # Configuration management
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
├── platform/infra/             # Infrastructure
│   └── deploy/
│       └── dockerfiles/        # Service Dockerfiles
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

Service logs and metrics are available in the Railway dashboard.

## Contributing

1. Follow coding standards in project rules
2. Write comprehensive tests for new features
3. Update documentation for API changes
4. Ensure no hardcoded credentials
5. Test both locally and in cloud before merging

## License

MIT License - see LICENSE file for details.

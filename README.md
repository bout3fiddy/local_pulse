# Local Pulse - Event Poster Analysis Platform

A comprehensive cloud-native platform for event poster ingestion, analysis, entity extraction, and multi-source enrichment. Send poster images via Telegram, and they automatically appear on your website with full event details, artist information, venue data, and more!

## 🚀 Quick Start: Send Your First Poster

The easiest way to add events to Local Pulse:

1. **Open Telegram** and search for your bot
2. **Send a poster image** (event flyer, concert poster, etc.)
3. **Get instant confirmation**: "✅ Image received! Processing will take about a minute..."
4. **Wait ~60 seconds** for AI analysis and enrichment
5. **Refresh your website** to see the new event with full details!

That's it! The entire pipeline runs automatically in the cloud.

## Architecture

### Production Deployment (GCP)

Local Pulse uses a **two-stage pipeline** architecture deployed on Google Cloud Platform:

**Stage 1: Combined Detection + Vision (Cloud Run)**

- Poster detection, cropping, SSCD deduplication
- QR code decoding and vision analysis
- Entity extraction with vision context
- Writes to Cloud SQL with `status='pending_enrichment'`

**Stage 2: Enrichment (Cloud Run)**

- Website scraping from QR codes
- Context-aware smart query generation
- Multi-provider API enrichment (Spotify, Google Places, Google KG)
- LLM-based relevance filtering and consolidation
- Updates to `status='enriched'`

**Frontend (Local/Cloud Run)**

- FastAPI web server with Jinja2 templates
- Displays enriched events from Supabase PostgreSQL
- Serves poster images from Google Cloud Storage
- Supabase Auth for user authentication (Google OAuth)
- Terminal-style UI with Berkeley Mono font

**Infrastructure**

- **Telegram Bot** (Cloud Run): Webhook service for receiving images, spam isolation
- **Ingestion Worker** (Cloud Run): Combined detection and vision processing
- **Enrichment Worker** (Cloud Run): Multi-provider entity enrichment
- **Frontend** (Cloud Run): Public-facing event discovery website
- **Database**: Supabase PostgreSQL (Cloud SQL compatible) for structured data storage
- **Storage**: Google Cloud Storage for poster images
- **Secrets**: Google Secret Manager for secure credential management
- **Auth**: Supabase Auth for frontend authentication

### Key Features

- 📱 **Telegram Bot**: Send poster images directly via Telegram for instant ingestion
- 🎨 **Vision Analysis**: AI-powered poster theme, style, and atmosphere detection
- 🎭 **Entity Extraction**: Automatic identification of performers, venues, events, and organizers
- 🎵 **Spotify Integration**: Rich music metadata (popularity, followers, genres, discography)
- 📍 **Google Places**: Venue enrichment (address, phone, ratings, hours, accessibility)
- 🔍 **Google Knowledge Graph**: Structured entity information with relationships
- 🌐 **Google Custom Search**: Intelligent web research for additional context
- 📱 **Social Media Discovery**: Automatic detection of Instagram, Facebook, Twitter, TikTok profiles
- 🔒 **Security**: All credentials in Google Secret Manager, no hardcoded secrets
- 🔄 **Deduplication**: SSCD embeddings for visual similarity detection
- 🛡️ **Spam Isolation**: Telegram bot runs in separate container to protect core APIs

## Quick Start

### Prerequisites

- Python 3.11+
- Poetry for dependency management
- Google Cloud SDK (`gcloud`) configured
- Access to Local Pulse GCP project (`localpulse-469114`)

### Installation

```bash
# Clone the repository
git clone <repository-url>
cd local_pulse

# Install dependencies
poetry install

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
MOONDREAM_API_KEY=your_moondream_key
GOOGLE_PLACES_API_KEY=your_google_places_key
GOOGLE_CSE_API_KEY=your_google_cse_key
GOOGLE_CSE_ID=your_cse_id
GOOGLE_KG_API_KEY=your_google_kg_key
SPOTIFY_CLIENT_ID=your_spotify_client_id
SPOTIFY_CLIENT_SECRET=your_spotify_client_secret

# Vision Model
MULTIMODAL_MODEL=google/gemini-2.5-flash-lite-preview-09-2025

# ==============================================================================
# STORAGE
# ==============================================================================
# Cloud Storage (for production)
GCS_BUCKET_NAME=localpulse-posters

# Local storage directory (fallback if GCS not configured)
POSTER_STORAGE_DIR=storage/posters
```

**Note:** The frontend uses Supabase for both database and authentication. Make sure to configure all Supabase variables before running the frontend.

## 📱 Complete Usage Guide

### The Automatic Pipeline: How It Works

When you send an image to the Telegram bot, here's the complete flow:

```
User sends image via Telegram
          ↓
┌───────────────────────────────┐
│      Telegram Bot             │  Receives webhook → Downloads image → Forwards
│      (Cloud Run)              │  Returns: "✅ Image received!"
└───────────┬───────────────────┘
            ↓
┌───────────────────────────────┐
│  Stage 1: Detection + Vision  │  Detects poster → Crops → Deduplicates
│  (Cloud Run)                  │  QR decode → Vision LLM → Entity extract
│                               │  Stores in GCS → Saves to DB
│  Status: pending_enrichment   │
└───────────┬───────────────────┘
            ↓ (Pub/Sub message in production, HTTP POST in local mode)
┌───────────────────────────────┐
│  Stage 2: Enrichment          │  Website scrape → Smart queries
│  (Cloud Run)                  │  Multi-provider APIs → LLM consolidation
│                               │  Updates DB with enriched data
│  Status: enriched             │
└───────────┬───────────────────┘
            ↓
┌───────────────────────────────┐
│       Frontend                │  Reads enriched events from Cloud SQL
│  (Local/Cloud Run)            │  Serves poster images from GCS
│                               │  Terminal-style event discovery UI
└───────────────────────────────┘
```

**Processing Time**: ~60 seconds from upload to website

### Step-by-Step: Sending Your First Poster

#### 1. Find Your Telegram Bot

- Open Telegram (mobile or desktop)
- Search for your bot or use the creation link
- Start a chat

#### 2. Send a Poster Image

- Photo of event poster/flyer
- Any image format (JPEG, PNG, etc.)
- Max size: 20MB
- **Only images** - text messages are ignored

#### 3. Get Confirmation

Within seconds:

```
✅ Image received! Processing will take about a minute. Check back soon.
```

#### 4. Wait for Processing

- **Ingestion**: ~5-10 seconds
- **Enrichment**: ~30-60 seconds
- **Total**: ~1 minute

#### 5. View on Website

Refresh your website to see the new event with:

- 🎨 Poster image
- 🎭 Event details
- 👥 Artist/performer bios
- 📍 Venue information
- 🔗 Social media links

### What Happens If...

#### ❌ Duplicate Image?

- Detected via SSCD visual similarity (95%+ threshold)
- Not processed (saves costs)
- Prevents duplicate events

#### ❌ Not a Poster?

- Moondream AI rejects non-posters
- Selfies, landscapes, etc. filtered out
- Saves processing time

#### ✅ Multiple Events on One Poster?

- All events extracted separately
- Each gets own page
- Entities linked across events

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

### Deploy Telegram Bot

```bash
# Setup secrets (one-time)
bash deployment/setup_telegram_secrets.sh

# Build and deploy
bash deployment/deploy_telegram.sh
```

Service URL: `https://telegram-bot-adwymjh2pa-ew.a.run.app`

**Features:**

- Receives images via Telegram webhook
- Automatically registers webhook URL on startup
- Forwards only images to ingestion API
- Sends confirmation messages to users
- Isolates spam traffic from core APIs
- Lightweight container (512Mi RAM, scales to zero)

**Testing:**

1. Send an image to your Telegram bot
2. Receive confirmation: "✅ Image received! Processing will take about a minute..."
3. Check ingestion API logs to verify forwarding

### Deploy Ingestion API

The ingestion API handles poster detection, cropping, deduplication, and storage. It also triggers the enrichment worker via HTTP.

#### Prerequisites

1. **Get Moondream API Key**: https://console.moondream.ai/
2. **Set Environment Variable**:
   ```bash
   export MOONDREAM_API_KEY="your_moondream_api_key"
   ```

#### Deploy

```bash
# Build and deploy
bash deployment/deploy_ingestion.sh
```

This configures:

- **MOONDREAM_API_KEY**: For poster detection and classification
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
#   "database_connected": true,
#   "moondream_api_configured": true
# }

# Check stats
curl https://ingestion-api-940133235587.europe-west1.run.app/api/v1/stats | jq .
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
3. **Step 1**: Moondream AI detects and crops poster
4. **Step 2**: Extracts SSCD embedding for deduplication
5. **Step 3**: Checks for visual duplicates in database (95%+ similarity)
6. **Step 4**: Stores cropped poster in Cloud Storage
7. **Step 5**: Saves metadata + embedding to database (status: pending_enrichment)
8. **Step 6**: **Triggers enrichment worker**
   - **Production**: Publishes to Pub/Sub topic `poster-enrichment`
   - **Local Mode**: Calls enrichment worker directly via HTTP POST
9. Returns acceptance status

**Automatic Enrichment Trigger:**

- **Production**: Uses Cloud Pub/Sub for async message delivery
- **Local Mode**: Uses HTTP POST to enrichment worker endpoint
- Fire-and-forget (doesn't wait for enrichment to complete)
- Returns response to user immediately

Service URL: `https://ingestion-api-940133235587.europe-west1.run.app`

### Deploy Enrichment Worker

```bash
# Build and deploy
bash deployment/deploy_enrichment.sh
```

Service URL: `https://enrichment-worker-940133235587.europe-west1.run.app`

### Security

All sensitive credentials are stored in Google Secret Manager:

- `TELEGRAM_BOT_TOKEN`: Telegram Bot API token
- `DATABASE_URL`: Cloud SQL connection string
- `OPENROUTER_API_KEY`: OpenRouter API key
- `MOONDREAM_API_KEY`: Moondream API key
- `GOOGLE_PLACES_API_KEY`: Google Places API key
- `GOOGLE_CSE_API_KEY`: Google Custom Search API key
- `GOOGLE_CSE_ID`: Custom Search Engine ID
- `GOOGLE_KG_API_KEY`: Google Knowledge Graph API key
- `SPOTIFY_CLIENT_ID`: Spotify client ID
- `SPOTIFY_CLIENT_SECRET`: Spotify client secret
- `MULTIMODAL_MODEL`: Vision model identifier

Services automatically fetch secrets on startup using Google Secret Manager.

## API Endpoints

### Telegram Bot

**POST** `/webhook`

- Receives Telegram webhook updates
- Filters for photo messages only
- Downloads and forwards images to ingestion API
- Sends confirmation to users

**GET** `/health`

- Health check endpoint

**GET** `/`

- Service information and webhook status

### Ingestion API

**POST** `/api/v1/ingest`

- Upload poster image (multipart/form-data)
- Returns: Acceptance status, poster ID, processing time

**GET** `/api/v1/health`

- Health check endpoint

**GET** `/api/v1/stats`

- Database statistics (poster counts)

### Enrichment Worker

**POST** `/process`

- Trigger enrichment for pending posters
- Returns: Number processed, success/failure stats

**GET** `/health`

- Health check endpoint

**POST** `/admin/update-statuses`

- Admin endpoint to update poster statuses to pending_enrichment

## Development

## Frontend

### Running the Frontend Locally

The frontend displays enriched events from Supabase PostgreSQL with a terminal-style UI and Supabase authentication.

**Prerequisites:**

- Google Cloud SDK authenticated (`gcloud auth application-default login`) - for Secret Manager access
- Supabase project configured (see Environment Variables section)
- All Supabase environment variables set in `.env` file

**Start the frontend:**

```bash
cd apps/frontend
./start.sh
```

This script automatically:

1. Loads Supabase configuration from environment variables or Secret Manager
2. Launches FastAPI server on port 8000

**Access the frontend:**

- Landing page: http://localhost:8000
- Health check: http://localhost:8000/health
- Event details: http://localhost:8000/event/{poster_id}

**Features:**

- 🎨 Poster images from GCS with signed URLs
- 🎭 Conditional rendering for different event types
- 🎵 Spotify embeds when available
- 📍 Venue details with Google Maps
- 🏷️ Atmosphere and genre tags
- 📱 Responsive design (mobile, tablet, desktop)
- 🔐 Supabase Auth with Google OAuth for user authentication
- ❤️ Like/unlike functionality for authenticated users

**Authentication:**

The frontend uses Supabase Auth for user authentication:

- **Google OAuth**: Users can sign in with their Google account
- **JWT Tokens**: Authentication tokens are managed by Supabase SDK
- **Protected Routes**: Like/unlike endpoints require authentication
- **Session Management**: Automatic token refresh and session persistence

To enable authentication, configure Supabase in your `.env` file (see Environment Variables section).

### Running Tests

```bash
# Run all tests
poetry run pytest

# Run specific test file
poetry run pytest tests/test_ingestion.py -v

# Run with coverage
poetry run pytest --cov=apps tests/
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
│   ├── telegram_bot/       # Telegram Bot (Cloud Run)
│   │   ├── main.py        # FastAPI webhook app
│   │   ├── webhook.py     # Telegram webhook handler
│   │   ├── config.py      # Configuration loader
│   │   └── requirements.txt # Minimal dependencies
│   ├── ingestion/          # Ingestion API (Cloud Run)
│   │   ├── api/           # FastAPI routes and dependencies
│   │   ├── core/          # Pipeline, database, storage
│   │   └── extractors/    # SSCD, Moondream
│   ├── enrichment_worker/  # Enrichment Worker (Cloud Run)
│   │   ├── main.py        # Worker polling logic
│   │   ├── api.py         # FastAPI endpoints
│   │   ├── config.py      # Configuration loader
│   │   └── secrets.py     # Secret Manager integration
│   └── de_onderbuik/      # Core enrichment pipeline
│       ├── scrapers/      # Extraction and enrichment
│       ├── enrichment/    # Provider integrations
│       └── extractors/    # Entity extraction
├── deployment/            # Docker and deployment scripts
│   ├── Dockerfile.telegram      # Telegram bot container
│   ├── deploy_telegram.sh       # Telegram bot deployment
│   └── setup_telegram_secrets.sh # Secret Manager setup
├── migrations/           # Database schema migrations
├── scripts/             # Utility scripts
├── tests/              # Test suite
│   └── test_telegram_bot.py # Telegram bot tests (18 tests)
├── outputs/            # Generated JSON outputs
└── storage/           # Local poster storage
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
# Telegram Bot
curl https://telegram-bot-adwymjh2pa-ew.a.run.app/health

# Ingestion API
curl https://ingestion-api-940133235587.europe-west1.run.app/api/v1/health

# Enrichment Worker
curl https://enrichment-worker-940133235587.europe-west1.run.app/health
```

### View Logs

```bash
# Telegram Bot logs
gcloud logging read "resource.type=cloud_run_revision AND resource.labels.service_name=telegram-bot" --project=localpulse-469114 --limit=50

# Ingestion API logs
gcloud logging read "resource.type=cloud_run_revision AND resource.labels.service_name=ingestion-api" --project=localpulse-469114 --limit=50

# Enrichment Worker logs
gcloud logging read "resource.type=cloud_run_revision AND resource.labels.service_name=enrichment-worker" --project=localpulse-469114 --limit=50
```

### Check Telegram Webhook

```bash
# Verify webhook is registered with Telegram
curl "https://api.telegram.org/bot<YOUR_BOT_TOKEN>/getWebhookInfo"

# Or check via bot service
curl https://telegram-bot-adwymjh2pa-ew.a.run.app/ | jq .webhook
```

### Database Queries

```bash
# Quick stats
gcloud sql connect de-onderbuik-db --user=postgres --project=localpulse-469114

# Then run:
SELECT status, COUNT(*) FROM posters GROUP BY status;
```

## 🔧 Troubleshooting

### Telegram Bot Issues

#### **Bot doesn't respond to images**

1. **Check webhook is configured**:

   ```bash
   curl https://telegram-bot-adwymjh2pa-ew.a.run.app/ | jq .webhook
   ```

   Should show: `"configured": true`

2. **Check bot logs**:

   ```bash
   gcloud logging read "resource.labels.service_name=telegram-bot" \
     --project=localpulse-469114 --limit=20
   ```

   Look for: "📸 Received photo from chat_id=..."

3. **Verify webhook with Telegram**:
   ```bash
   curl "https://api.telegram.org/bot<YOUR_TOKEN>/getWebhookInfo"
   ```
   Should show your webhook URL

#### **Bot receives image but ingestion fails**

1. **Check ingestion API health**:

   ```bash
   curl https://ingestion-api-940133235587.europe-west1.run.app/api/v1/health
   ```

2. **Check ingestion logs**:

   ```bash
   gcloud logging read "resource.labels.service_name=ingestion-api" \
     --project=localpulse-469114 --limit=20
   ```

   Look for errors after "📥 Received poster upload"

3. **Common causes**:
   - Moondream API key expired/invalid
   - Database connection issue
   - Image too large (>20MB)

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

   Look for: "✅ Enrichment complete"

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
   # Create a log bundle
   mkdir -p debug_logs
   gcloud logging read "resource.labels.service_name=telegram-bot" \
     --limit=50 > debug_logs/telegram.log
   gcloud logging read "resource.labels.service_name=ingestion-api" \
     --limit=50 > debug_logs/ingestion.log
   gcloud logging read "resource.labels.service_name=enrichment-worker" \
     --limit=50 > debug_logs/enrichment.log
   ```

2. **Check service status**:

   ```bash
   curl https://telegram-bot-adwymjh2pa-ew.a.run.app/health
   curl https://ingestion-api-940133235587.europe-west1.run.app/api/v1/health
   curl https://enrichment-worker-940133235587.europe-west1.run.app/health
   ```

3. **Database state**:
   ```sql
   -- Check poster counts by status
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

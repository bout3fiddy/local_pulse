# Local Pulse - Event Poster Analysis Platform

A comprehensive cloud-native platform for event poster ingestion, analysis, entity extraction, and multi-source enrichment.

## Architecture

### Production Deployment (GCP)

- **Ingestion API** (Cloud Run): Poster detection, cropping, SSCD deduplication, Cloud Storage upload
- **Enrichment Worker** (Cloud Run): Vision analysis, entity extraction, multi-provider enrichment
- **Database**: Cloud SQL PostgreSQL for structured data storage
- **Storage**: Google Cloud Storage for poster images
- **Secrets**: Google Secret Manager for secure credential management

### Key Features

- 🎨 **Vision Analysis**: AI-powered poster theme, style, and atmosphere detection
- 🎭 **Entity Extraction**: Automatic identification of performers, venues, events, and organizers
- 🎵 **Spotify Integration**: Rich music metadata (popularity, followers, genres, discography)
- 📍 **Google Places**: Venue enrichment (address, phone, ratings, hours, accessibility)
- 🔍 **Google Knowledge Graph**: Structured entity information with relationships
- 🌐 **Google Custom Search**: Intelligent web research for additional context
- 📱 **Social Media Discovery**: Automatic detection of Instagram, Facebook, Twitter, TikTok profiles
- 🔒 **Security**: All credentials in Google Secret Manager, no hardcoded secrets
- 🔄 **Deduplication**: SSCD embeddings for visual similarity detection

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
cp .env.example .env
# Edit .env and add your API keys (see Environment Variables section)
```

### Environment Variables

Create a `.env` file in the project root:

```bash
# Database (for local development)
DATABASE_URL=postgresql://postgres:MQF7GEvnuwiWrlCJ9Ixf2YxLRhiG0j-c@104.155.57.169:5432/de-onderbuik-db

# For local database (if running PostgreSQL locally)
LOCAL_DATABASE_URL=postgresql://user@localhost:5432/de_onderbuik_db

# API Keys (required for enrichment)
OPENROUTER_API_KEY=your_openrouter_key
MOONDREAM_API_KEY=your_moondream_key
GOOGLE_PLACES_API_KEY=your_google_places_key
GOOGLE_CSE_API_KEY=your_google_cse_key
GOOGLE_CSE_ID=your_cse_id
GOOGLE_KG_API_KEY=your_google_kg_key
SPOTIFY_CLIENT_ID=your_spotify_client_id
SPOTIFY_CLIENT_SECRET=your_spotify_client_secret

# Vision Model
MULTIMODAL_MODEL=google/gemini-2.0-flash-lite

# Cloud Storage (for production)
GCS_BUCKET_NAME=localpulse-posters
```

## Usage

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

### Deploy Ingestion API

```bash
# Set Moondream API key
export MOONDREAM_API_KEY="your_key_here"

# Build and deploy
bash deployment/deploy_ingestion.sh
```

Service URL: `https://ingestion-api-940133235587.europe-west1.run.app`

### Deploy Enrichment Worker

```bash
# Build and deploy
bash deployment/deploy_enrichment.sh
```

Service URL: `https://enrichment-worker-940133235587.europe-west1.run.app`

### Security

All sensitive credentials are stored in Google Secret Manager:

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
├── migrations/           # Database schema migrations
├── scripts/             # Utility scripts
├── tests/              # Test suite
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
# Ingestion API
curl https://ingestion-api-940133235587.europe-west1.run.app/api/v1/health

# Enrichment Worker
curl https://enrichment-worker-940133235587.europe-west1.run.app/health
```

### View Logs

```bash
# Ingestion API logs
gcloud logging read "resource.type=cloud_run_revision AND resource.labels.service_name=ingestion-api" --project=localpulse-469114 --limit=50

# Enrichment Worker logs
gcloud logging read "resource.type=cloud_run_revision AND resource.labels.service_name=enrichment-worker" --project=localpulse-469114 --limit=50
```

### Database Queries

```bash
# Quick stats
gcloud sql connect de-onderbuik-db --user=postgres --project=localpulse-469114

# Then run:
SELECT status, COUNT(*) FROM posters GROUP BY status;
```

## Troubleshooting

### Common Issues

**Import Errors**

```bash
# Ensure PYTHONPATH includes project root
export PYTHONPATH=/path/to/local_pulse:$PYTHONPATH
```

**Database Connection Issues**

```bash
# Check Cloud SQL authorized networks
gcloud sql instances describe de-onderbuik-db --project=localpulse-469114

# Verify credentials in Secret Manager
gcloud secrets versions access latest --secret=DATABASE_URL --project=localpulse-469114
```

**Deployment Failures**

```bash
# Check recent logs for errors
gcloud logging read "resource.type=cloud_run_revision" --project=localpulse-469114 --limit=100

# Verify secrets are accessible
gcloud secrets list --project=localpulse-469114
```

## Contributing

1. Follow coding standards in project rules
2. Write comprehensive tests for new features
3. Update documentation for API changes
4. Ensure no hardcoded credentials
5. Test both locally and in cloud before merging

## License

MIT License - see LICENSE file for details.

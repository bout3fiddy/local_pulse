# De Onderbuik Frontend

Terminal-style web interface for displaying enriched event data from Cloud SQL.

## Features

- ✅ **Database-First**: Queries enriched event data from PostgreSQL
- ✅ **Conditional Rendering**: Adapts to different event types (music, talks, workshops, etc.)
- ✅ **Spotify Integration**: Shows Spotify embeds when available
- ✅ **Venue Details**: Google Places data with maps
- ✅ **GCS Images**: Serves poster images via signed URLs
- ✅ **Terminal Aesthetic**: Retro TUI design with Berkeley Mono font
- ✅ **Responsive**: Mobile, tablet, desktop support

## Architecture

**Local Development:**
```
Frontend (Local Dev)
├─ FastAPI Server (localhost:8000)
├─ Cloud SQL Proxy (localhost:5433)
├─ PostgreSQL Database (Cloud SQL)
└─ GCS Bucket (poster images)
```

**Production:**
```
Dynamic Frontend (Cloud Run)
├─ FastAPI Service (min-instances=1)
├─ Cloud SQL Database (via Cloud SQL instance)
├─ GCS Bucket (poster images)
└─ HTTPS Load Balancer / Domain Mapping (localpulse.nl)
```

## Setup

### 1. Install Dependencies

The project uses Poetry. Dependencies are already defined in `pyproject.toml`.

```bash
# From project root
poetry install
```

### 2. Configure Database

The app automatically fetches `DATABASE_URL` from **Google Cloud Secret Manager**.

**Cloud SQL Instance**:

```
localpulse-469114:europe-west1:de-onderbuik-db
```

**Connection Method**: Cloud SQL Proxy (port 5433)

The startup script handles:

1. Fetching credentials from Secret Manager
2. Starting Cloud SQL Proxy if needed
3. Rebuilding connection URL for localhost:5433

### 3. Start the Server

```bash
./start.sh
```

This script will:

1. Check if Cloud SQL Proxy is running
2. Start it if needed (port 5433)
3. Launch FastAPI server (port 8000)

### 4. Access the App

- **Landing Page**: http://localhost:8000
- **Health Check**: http://localhost:8000/health
- **Event Page**: http://localhost:8000/event/{poster_id}

## Project Structure

```
apps/frontend/
├── main.py              # FastAPI app & routes (local dev only)
├── static_generator.py  # Static site generator (production)
├── pubsub_bridge.py     # Pub/Sub bridge service (production)
├── database.py          # PostgreSQL queries
├── models.py            # Pydantic models
├── config.py            # Settings
├── templates/           # Jinja2 templates
│   ├── base.html.j2
│   ├── landing.html.j2
│   ├── event_page.html.j2
│   └── components/      # (future: reusable components)
├── static/
│   └── css/
│       └── terminal.css
├── start.sh             # Development server script
├── requirements.txt      # Full dependencies (for local dev)
└── requirements_static.txt  # Minimal dependencies (for static generator)
```

## Database Schema (Reference)

The app queries these tables:

### `posters`

- `poster_id` (UUID, PK)
- `file_path` (GCS path)
- `status` ('enriched' only shown)
- `poster_text`, `overall_theme`, `visual_style`, `atmosphere`, `target_audience`

### `events`

- `event_id` (PK)
- `poster_id` (FK)
- `title`, `description`, `schedule`, `location`, `performers`, `pricing`

### `entities`

- `entity_id` (PK)
- `poster_id` (FK)
- `name`, `entity_type` (Musician/Venue/DJ/etc.)
- `social_media` (JSONB): website, instagram, facebook, youtube
- `google_places` (JSONB): address, rating, phone, hours
- `spotify` (JSONB): url, genres, followers

## Template System

### Base Template (`base.html.j2`)

- Header with site name
- Footer with ASCII art
- Breadcrumb navigation

### Landing Page (`landing.html.j2`)

- Lists all enriched events
- Shows poster images, dates, venues, performers
- Links to event detail pages

### Event Page (`event_page.html.j2`)

**Conditional Sections:**

- ✅ Event header (always shown)
- ✅ Poster image (from GCS signed URL)
- ✅ Performers section (only if performers exist)
- ✅ Spotify embeds (only if `entity.spotify.url` exists)
- ✅ Venue section (only if venue with Google Places data exists)

This design supports **any event type**:

- **Music events**: Shows Spotify embeds
- **Talk events**: Shows speakers (no Spotify)
- **Workshop events**: Shows instructors
- **Mixed events**: Shows whatever data is available

## Image Serving

**Method**: GCS Signed URLs

1. Query database for `poster.file_path` (e.g., `gs://localpulse-posters/posters/accepted/20251013_133506.jpg`)
2. Generate signed URL with 1-hour expiration
3. Browser fetches image directly from GCS (no backend proxy)

**Benefits**:

- ✅ Free (no signed URL generation cost)
- ✅ Fast (browser fetches from GCS CDN)
- ✅ Scalable (no local storage needed)
- ✅ Secure (URLs expire after 1 hour)

**Cost**: $0 for signed URLs + ~$0.12/GB bandwidth (only when images downloaded)

## Development Workflow

### Hot Reload

FastAPI runs with `--reload` flag, so changes to Python files auto-reload.

CSS changes require browser refresh.

### Adding New Event Types

The template is already generic! To support new types:

1. **No code changes needed** - template adapts automatically
2. Optional: Add new conditional blocks in `event_page.html.j2`:

```jinja2
{% if entity.instagram_photos %}
<div class="photo-gallery">
    <!-- Display Instagram photos -->
</div>
{% endif %}
```

### Testing

```bash
# Check health
curl http://localhost:8000/health

# List events (API)
curl http://localhost:8000/ | head

# Get specific event
curl http://localhost:8000/event/<poster_id>
```

## Deployment

The frontend is deployed as a **dynamic FastAPI service** on Cloud Run with `min-instances=1` to eliminate cold starts. Static HTML generation, Pub/Sub triggers, and the GCS-hosted site are removed.

### Deploy to Cloud Run

```bash
./deployment/deploy_frontend.sh
```

Key settings in the deploy script:
- `--min-instances 1` (always warm)
- `--max-instances 10`
- `--concurrency 80`
- `--set-cloudsql-instances localpulse-469114:europe-west1:de-onderbuik-db`
- `--set-env-vars GCS_BUCKET_NAME=localpulse-posters`
- `--set-env-vars SITE_URL=https://localpulse.nl`
- `--set-secrets DATABASE_URL=DATABASE_URL:latest`

### Domain / Load Balancer
- Either map the custom domain directly to the Cloud Run service via `gcloud run domain-mappings create`.
- Or update the existing load balancer URL map to route to the Cloud Run backend (serverless NEG).

### Cost
- Cloud Run (min=1, 512Mi, 1 vCPU): ~€10-15/month
- GCS posters + bandwidth as before

## Troubleshooting

### Proxy won't start

```bash
# Check if already running
lsof -i :5433

# View logs
tail /tmp/cloud-sql-proxy-frontend.log

# Restart manually
killall cloud-sql-proxy
cloud-sql-proxy localpulse-469114:europe-west1:de-onderbuik-db --port 5433
```

### Database connection fails

```bash
# Check database credentials
psql -h localhost -p 5433 -U postgres -d de-onderbuik-db

# Verify Application Default Credentials
gcloud auth application-default login
```

### No events showing

```bash
# Check database has enriched events
psql -h localhost -p 5433 -U postgres -d de-onderbuik-db \
  -c "SELECT COUNT(*) FROM posters WHERE status='enriched';"

# Run enrichment if needed
cd ../..
./scripts/run_cloud_pipeline.sh images/some_poster.jpg
```

## Tech Stack

- **FastAPI**: Modern Python web framework
- **Jinja2**: Template engine
- **asyncpg**: Async PostgreSQL driver
- **Google Cloud Storage**: Image hosting
- **Cloud SQL Proxy**: Secure database connection
- **Pydantic**: Data validation
- **Uvicorn**: ASGI server

## Performance

- **Page Load**: ~100-200ms (database query + template render)
- **Image Load**: ~200-400ms (GCS signed URL fetch)
- **Database Pool**: 2-10 connections
- **Memory**: ~50MB (idle), ~200MB (under load)

## Next Steps

1. Add search/filter functionality
2. Add pagination for landing page
3. Add map view for venues
4. Add event calendar view
5. Add social sharing buttons

# Vision Worker - Stage 2 of Three-Stage Pipeline

## Purpose

Lightweight service that performs vision/OCR analysis on event posters. Extracts structured data (entities, events, context) without external enrichment.

## Stage Position

```
Stage 1 (Ingestion) → Stage 2 (Vision/OCR) → Stage 3 (Enrichment)
                           ↑ YOU ARE HERE
```

## Key Features

- Simple vision/OCR analysis using Gemini 2.0 Flash Lite or Moonshot
- Entity detection with confidence scores
- Event extraction with structured datetimes
- Vision context analysis (theme, style, atmosphere)
- Generates context-aware search queries for Stage 3
- Stores results in `vision_analysis` table for reuse

## Architecture

```
Input: Poster image (from GCS or local)
   ↓
Vision Model (Gemini/Moonshot)
   ↓
Structured JSON: {entities, events, poster_text, vision_context}
   ↓
Database: vision_analysis table
   ↓
Status Update: pending_vision → pending_enrichment
```

## Configuration

Set environment variables:

```bash
DATABASE_URL=postgresql://user:pass@localhost:5432/de_onderbuik_db
VISION_MODEL=google/gemini-2.0-flash-lite  # Or moondream/v2
OPENROUTER_API_KEY=sk-...                  # Or MOONSHOT_API_KEY
PROMPT_VERSION=v1                          # Track prompt iterations
BATCH_SIZE=5
GCS_BUCKET=localpulse-posters
```

## API Endpoints

### POST /process

Process pending posters for vision analysis.

**Request**:

```json
{
  "poster_id": "optional-uuid" // Process specific poster or batch
}
```

**Response**:

```json
{
  "status": "success",
  "processed": 5,
  "failed": 0,
  "total": 5
}
```

### GET /health

Health check endpoint.

### GET /

Service information.

## Local Testing

```bash
# Setup local database
python scripts/setup_local_three_stage.py

# Run vision worker locally
cd apps/vision_worker
uvicorn main:app --reload --port 8001

# Trigger vision processing
curl -X POST http://localhost:8001/process
```

## Output Schema

Vision analysis produces:

```json
{
  "poster_text": "Extracted OCR text",
  "entities": [
    {
      "name": "HONEY BLONDE",
      "entity_type": "Musician",
      "confidence": 0.95,
      "insights": "Punk band performing",
      "is_musical": true,
      "search_query": "HONEY BLONDE punk band musician Utrecht"
    }
  ],
  "events": [
    {
      "title": "Punk Night",
      "datetime": "2025-10-25T20:00:00+02:00",
      "location": "Venue Name",
      "performers": ["HONEY BLONDE", "Band 2"]
    }
  ],
  "vision_context": {
    "overall_theme": "Punk music festival",
    "atmosphere_tags": ["energetic", "underground", "rebellious"],
    "genre_hints": ["punk", "indie rock"]
  }
}
```

## Why Separate from Enrichment?

1. **Stability**: Vision prompts rarely change, can run independently
2. **Cost**: Vision API costs separate from enrichment API costs
3. **Iteration**: Can improve prompts without re-running expensive enrichment
4. **Clarity**: Clear separation of vision analysis vs external data gathering
5. **Reuse**: Vision results cached for multiple enrichment strategies

## Dependencies

Minimal dependencies:

- FastAPI
- asyncpg
- Pillow
- google-cloud-storage
- requests/aiohttp (for vision API)

No enrichment providers, no ML models - just vision API calls.

## Deployment

```bash
# Build Docker image
docker build -f deployment/Dockerfile.vision -t vision-worker .

# Deploy to Cloud Run
gcloud run deploy vision-worker \
  --image europe-west1-docker.pkg.dev/.../vision:latest \
  --region europe-west1 \
  --memory 2Gi \
  --timeout 300
```

## Monitoring

Check vision processing status:

```sql
-- Pending vision analysis
SELECT COUNT(*) FROM posters WHERE vision_status = 'pending_vision';

-- Completed vision analysis
SELECT COUNT(*) FROM vision_analysis;

-- Failed vision analysis
SELECT COUNT(*) FROM posters WHERE vision_status = 'vision_failed';
```

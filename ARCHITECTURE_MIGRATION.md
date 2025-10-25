# Architecture Migration: Three-Stage → Two-Stage Pipeline

## New Two-Stage Architecture (ACTIVE)

### Stage 1: Combined Detection + Vision Worker

**Service**: `apps/detection_vision_worker/`
**Container**: `deployment/Dockerfile.detection_vision`
**Deploy**: `deployment/deploy_detection_vision.sh`

**Responsibilities**:

- Poster detection & cropping (Moondream)
- SSCD deduplication (ResNet50)
- QR code detection (QReader + LLM fallback)
- Vision analysis (OpenRouter multimodal)
- Database writes: `posters` + `vision_analysis` tables
- Status: → `pending_enrichment` (NO vision_status)

### Stage 2: Enrichment Worker

**Service**: `apps/enrichment_worker/`
**Container**: `deployment/Dockerfile.enrichment`
**Entrypoint**: Uses `apps/de_onderbuik/enrichment/enrichment_with_vision.py`

**Responsibilities**:

- Load vision data from `vision_analysis` table
- **NEW**: Scrape QR websites using `apps/shared/website_scraper.py`
- Smart search query generation
- Multi-provider enrichment (Spotify, Google CSE, Places)
- LLM consolidation
- Description enhancement
- Status: `pending_enrichment` → `enriched`

## Legacy Code (TO BE REMOVED)

### ❌ apps/ingestion/

**Status**: LEGACY - Replaced by `apps/detection_vision_worker/`
**Removal**: After validating combined worker in production

**Contains**:

- `apps/ingestion/core/pipeline.py` - Old ingestion pipeline
- `apps/ingestion/api/` - FastAPI routes
- `apps/ingestion/extractors/` - SHARED with new worker (keep for now)

### ❌ apps/vision_worker/

**Status**: LEGACY - Merged into `apps/detection_vision_worker/`
**Removal**: After validating combined worker in production

**Contains**:

- `apps/vision_worker/main.py` - Old vision FastAPI
- `apps/vision_worker/vision_processor.py` - Vision logic (duplicated)
- `apps/vision_worker/qr_decoder.py` - SHARED with new worker (keep)

## Shared/Keep Modules

### ✅ apps/shared/

- `entity_types.py` - EntityType enum (ACTIVE)
- `website_scraper.py` - NEW utility for Stage 2 enrichment (ACTIVE)

### ✅ apps/de_onderbuik/

- All enrichment modules (ACTIVE)
- All scrapers (ACTIVE)
- Core utilities (ACTIVE)

### ✅ apps/enrichment_worker/

- Stage 2 enrichment service (ACTIVE)
- Updated to use `enrichment_with_vision.py`

### ✅ apps/frontend/

- Frontend service (ACTIVE, unchanged)

### ❓ apps/telegram_bot/

- Telegram interface (INACTIVE but not legacy)

## Migration Checklist

### Phase 1: Validation (COMPLETE ✅)

- [x] Combined worker created and tested
- [x] Website scraping moved to Stage 2
- [x] End-to-end pipeline validated with real database
- [x] Output quality matches original pipeline

### Phase 2: Production Deployment (PENDING)

- [ ] Deploy combined worker to Cloud Run (canary)
- [ ] Route test traffic
- [ ] Monitor metrics (cost, latency, quality)
- [ ] Full production cutover

### Phase 3: Cleanup (PENDING)

- [ ] Remove `apps/ingestion/` (except shared extractors)
- [ ] Remove `apps/vision_worker/` (except shared qr_decoder)
- [ ] Update all documentation
- [ ] Update deployment scripts
- [ ] Archive old Dockerfiles

## Scripts Updated

### ✅ Updated for Two-Stage

- `scripts/pipeline/run_local_pipeline_end_to_end.py` - Now uses combined worker

### ⚠️ Need Updates

- `scripts/pipeline/run_cloud_pipeline_end_to_end.py`
- `scripts/pipeline/trigger_enrichment.py`
- `scripts/pipeline/reprocess_all_posters.py`
- All scripts referencing `vision_status`

## Database Schema

### No Changes Needed

Current schema already supports two-stage architecture:

- `posters.status` - Main status field (pending_enrichment → enriched)
- `vision_analysis` table - Stores vision + QR data
- QR URL stored in `vision_analysis.vision_result` JSON (no new columns needed)

### Optional Future Enhancement

Add dedicated columns if needed:

- `vision_analysis.website_url TEXT`
- `vision_analysis.website_source TEXT`

Currently works fine with JSON storage in `vision_result`.

## Cost Impact

**Before** (3-stage): $0.039 per poster initial processing
**After** (2-stage): ~$0.039 per poster (same cost, simpler architecture)

**Benefits**:

- Reduced container count: 3 → 2 services
- Faster cold starts (single model load)
- Simpler operations (fewer deployments, clearer status flow)
- Same quality output

## Testing Results

**Tested Posters**:

1. IMG_8257.jpg (Illustratiemarkt) - QR code detected ✅, website scraped ✅
2. 0045F346.JPG (Beach Bunny) - No QR, enrichment successful ✅

**Pipeline Performance**:

- Stage 1: 14-16s (detection + vision)
- Stage 2: 12s (enrichment + website scraping)
- Total: ~27s end-to-end

**Quality**: Identical to original three-stage pipeline

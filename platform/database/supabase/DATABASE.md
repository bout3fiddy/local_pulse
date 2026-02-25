# Local Pulse Database Documentation

> **Data Dictionary** for the Local Pulse event poster platform.
> Last updated: 2026-02-08

## Table of Contents

- [Overview](#overview)
- [Data Flow](#data-flow)
- [Quick Reference](#quick-reference)
- [Tables](#tables)
- [Storage Buckets](#storage-buckets)
- [Row Level Security (RLS)](#row-level-security-rls)
- [Data Lifecycle](#data-lifecycle)
- [Setting Up a New Database](#setting-up-a-new-database)

---

## Overview

Local Pulse uses **Supabase** (PostgreSQL) as its database. The system processes event posters through an AI pipeline that extracts event information.

### Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                         LOCAL PULSE                                  │
├─────────────────────────────────────────────────────────────────────┤
│                                                                      │
│   ┌──────────────┐    ┌──────────────┐    ┌──────────────┐         │
│   │  INGESTION   │───▶│  ENRICHMENT  │───▶│   FRONTEND   │         │
│   │   Service    │    │   Service    │    │   Service    │         │
│   └──────────────┘    └──────────────┘    └──────────────┘         │
│          │                   │                   │                  │
│          ▼                   ▼                   ▼                  │
│   ┌─────────────────────────────────────────────────────┐          │
│   │                    SUPABASE                          │          │
│   │  ┌─────────┐ ┌────────┐ ┌──────────┐ ┌───────────┐ │          │
│   │  │ posters │ │ events │ │ entities │ │  storage  │ │          │
│   │  └─────────┘ └────────┘ └──────────┘ └───────────┘ │          │
│   └─────────────────────────────────────────────────────┘          │
│                                                                      │
└─────────────────────────────────────────────────────────────────────┘
```

### Services

| Service | Location | Purpose | Database Access |
|---------|----------|---------|-----------------|
| **Ingestion** | `apps/ingestion/` | Receives poster uploads, validates images | WRITE: posters |
| **Enrichment** | `services/enrichment-worker/` | AI processing, entity extraction | READ/WRITE: all core tables |
| **Frontend** | `services/public-runtime/` | Web app, user interactions | READ: most tables, WRITE: user data |

---

## Data Flow

```
USER UPLOADS POSTER IMAGE
         │
         ▼
┌─────────────────────────────────────────────────────────────┐
│ 1. INGESTION                                                 │
│    - Image saved to storage bucket "posters"                │
│    - Row created in `posters` table (status: pending)       │
│    - Written by: apps/ingestion/core/combined_processor.py  │
└─────────────────────────────────────────────────────────────┘
         │
         ▼
┌─────────────────────────────────────────────────────────────┐
│ 2. PRE-ENRICHMENT (Vision AI)                               │
│    - AI analyzes poster image                               │
│    - Results saved to `vision_analysis` table               │
│    - Written by: services/enrichment-worker/pre_enrichment.py          │
└─────────────────────────────────────────────────────────────┘
         │
         ▼
┌─────────────────────────────────────────────────────────────┐
│ 3. DEEP ENRICHMENT                                          │
│    - Entities extracted → `entities` table                  │
│    - Events extracted → `events` table                      │
│    - External APIs called (Spotify, Google Places, etc.)    │
│    - API costs tracked in `api_call_metrics`                │
│    - Written by: services/enrichment-worker/deep_enrichment.py         │
└─────────────────────────────────────────────────────────────┘
         │
         ▼
┌─────────────────────────────────────────────────────────────┐
│ 4. COMPILATION                                              │
│    - Pulse Script generated (markdown summary)              │
│    - `posters.compiled_pulse_script` updated                │
│    - `posters.search_blob` updated for search               │
│    - Written by: services/enrichment-worker/compiler/pulse_compiler.py │
└─────────────────────────────────────────────────────────────┘
         │
         ▼
┌─────────────────────────────────────────────────────────────┐
│ 5. FRONTEND DISPLAYS                                        │
│    - Reads from posters, events, entities                   │
│    - User can like events → `event_likes`                   │
│    - User can save drafts → `poster_drafts`                 │
│    - Read by: services/public-runtime/database.py                     │
└─────────────────────────────────────────────────────────────┘
```

---

## Quick Reference

### Tables Summary

| Table | Purpose | Written By | Read By |
|-------|---------|------------|---------|
| `posters` | Main poster records | ingestion, enrichment | all services |
| `events` | Extracted event data | enrichment | frontend |
| `entities` | Artists, venues, promoters | enrichment | frontend |
| `vision_analysis` | AI vision results | enrichment | frontend |
| `poster_drafts` | User upload drafts | frontend | frontend |
| `event_likes` | User saved events | frontend | frontend |

**Notes:**
- Artist/illustrator attribution is not stored in a dedicated table.
| `user_profiles` | User accounts | frontend | frontend |
| `api_call_metrics` | API call costs | enrichment | - |
| `poster_costs` | Cost per poster | enrichment | - |
| `entity_cache` | Cached entity lookups | enrichment | enrichment |
| `event_types_registry` | Event type definitions | enrichment | enrichment |
| `search_telemetry` | Product analytics (admin-only) | frontend | admin |
| `telemetry_rollup_daily` | Daily telemetry rollups (admin-only) | analytics rollup job | admin |
| `telemetry_rollup_top_queries_daily` | Top queries rollups (admin-only) | analytics rollup job | admin |
| `telemetry_rollup_top_posters_weekly` | Top posters rollups (admin-only) | analytics rollup job | admin |
| `telemetry_sync_state` | Analytics sync state (admin-only) | admin analytics service | admin |
| `ops_sentry_project_stats_daily` | Daily Sentry project stats (admin-only) | analytics ingest job | admin |
| `ops_sentry_top_issues_daily` | Daily Sentry top issues (admin-only) | analytics ingest job | admin |
| `finance_costs_daily` | Unified daily costs (admin-only) | analytics ingest job | admin |
| `finance_gcp_costs_daily` | Daily GCP billing rollups (admin-only) | analytics ingest job | admin |
| `finance_openrouter_usage_daily` | Daily OpenRouter usage (admin-only) | analytics ingest job | admin |
| `ga_daily_acquisition` | Daily GA4 acquisition rollups (admin-only) | analytics ingest job | admin |
| `ga_daily_geo_device` | Daily GA4 geo/device rollups (admin-only) | analytics ingest job | admin |
| `consent_records` | Consent audit trail (admin-only) | frontend | admin |

### Foreign Key Relationships

```
posters (poster_id)
    │
    ├──── events.poster_id
    ├──── entities.poster_id
    ├──── vision_analysis.poster_id
    ├──── api_call_metrics.poster_id
    ├──── poster_costs.poster_id
    └──── event_likes.poster_id

user_profiles (id)
    │
    └──── event_likes.user_id
```

---

## Tables

### `posters`

> **The main table.** Every uploaded poster has one row here.

**Written by:**
- `apps/ingestion/core/combined_processor.py` - Creates initial record
- `services/enrichment-worker/pre_enrichment.py` - Updates vision status
- `services/enrichment-worker/deep_enrichment.py` - Updates enrichment status
- `services/enrichment-worker/compiler/pulse_compiler.py` - Writes compiled_pulse_script, search_blob

**Read by:**
- `services/public-runtime/database.py` - Main queries for display
- All enrichment services

**Columns:**

| Column | Type | Description |
|--------|------|-------------|
| `poster_id` | UUID (PK) | Unique identifier |
| `text_hash` | VARCHAR(64) | Hash of extracted text (deduplication) |
| `file_path` | TEXT | Path in storage bucket |
| `region` | TEXT | Derived region code (e.g., `US`) or `unknown` |
| `status` | TEXT | `pending_enrichment` → `enriched` → `compiled` |
| `vision_status` | TEXT | `pending_vision` → `completed` |
| `extracted_text` | TEXT | OCR text from poster |
| `compiled_pulse_script` | TEXT | Final markdown summary |
| `search_blob` | JSONB | Searchable metadata for landing page |
| `search_tsv` | TSVECTOR | Generated full-text search vector for `search_blob.full_text` |
| `search_tsv_simple` | TSVECTOR | Generated language-agnostic full-text search vector for `search_blob.full_text` (`simple` config) |
| `search_tsv_simple_unaccent` | TSVECTOR | Generated language-agnostic full-text search vector for `search_blob.full_text` with accent folding (`unaccent`) |
| `uploaded_by` | VARCHAR(255) | User email who uploaded |
| `created_at` | TIMESTAMPTZ | Upload time |
| `enriched_at` | TIMESTAMPTZ | When enrichment completed |
| `compiled_at` | TIMESTAMP | When compilation completed |

**Notes:**
- Summary HTML is not stored in the database; the UI derives summaries from `compiled_pulse_script`.

**Status Values:**
- `pending_enrichment` - Just uploaded, waiting for processing
- `enriched` - AI processing complete
- `compiled` - Pulse script generated, ready to display
- `failed` - Processing failed (see `failed_reason`)

---

### `events`

> **Extracted event data.** One poster can have multiple events (recurring, multi-day).

**Written by:**
- `services/enrichment-worker/repositories/event_repository.py`
- `services/enrichment-worker/services/vision_storage.py`

**Read by:**
- `services/public-runtime/database.py`
- `services/public-runtime/repositories/event_repository.py`

**Columns:**

| Column | Type | Description |
|--------|------|-------------|
| `event_id` | SERIAL (PK) | Auto-incrementing ID |
| `poster_id` | UUID (FK) | Links to posters table |
| `title` | TEXT | Event name |
| `description` | TEXT | Event description |
| `event_datetime` | TIMESTAMPTZ | Primary event date/time |
| `event_datetimes` | TIMESTAMPTZ[] | Multiple dates (recurring) |
| `location` | TEXT | Venue name/address |
| `performers` | TEXT[] | List of performer names |
| `pricing` | JSONB | Ticket prices |
| `is_recurring` | BOOLEAN | Has multiple dates? |
| `is_multi_day` | BOOLEAN | Festival/multi-day event? |

---

### `entities`

> **Extracted entities.** Artists, venues, promoters, etc.

**Written by:**
- `services/enrichment-worker/services/vision_storage.py`
- `services/enrichment-worker/deep_enrichment.py`
- `services/enrichment-worker/services/entity_validator.py`

**Read by:**
- `services/public-runtime/repositories/performer_repository.py`
- `services/public-runtime/database.py`

**Columns:**

| Column | Type | Description |
|--------|------|-------------|
| `entity_id` | SERIAL (PK) | Auto-incrementing ID |
| `poster_id` | UUID (FK) | Links to posters table |
| `name` | TEXT | Entity name |
| `entity_type` | TEXT | `performer`, `venue`, `promoter`, `dj`, etc. |
| `is_musical` | BOOLEAN | Is this a musical act? |
| `spotify` | JSONB | Spotify data (artist ID, genres, etc.) |
| `soundcloud` | JSONB | SoundCloud data (followers, tracks, embeds, etc.) |
| `google_places` | JSONB | Venue data (address, coords, etc.) |
| `social_media` | JSONB | Social links |
| `confidence` | NUMERIC | AI confidence score (0-1) |

**Entity Types:**
- `performer` - Musical artist, DJ, band
- `venue` - Event location
- `promoter` - Event organizer
- `dj` - Specifically a DJ
- `headliner` - Main act
- `support` - Opening act

---

### `vision_analysis`

> **AI vision results.** Raw output from GPT-4 Vision analysis.

**Written by:**
- `services/enrichment-worker/services/vision_storage.py`
- `services/enrichment-worker/pre_enrichment.py`

**Read by:**
- `services/enrichment-worker/compiler/pulse_compiler.py`
- `services/public-runtime/api/edit_routes.py`

**Columns:**

| Column | Type | Description |
|--------|------|-------------|
| `poster_id` | UUID (PK, FK) | One-to-one with posters |
| `vision_model` | TEXT | Model used (e.g., `gpt-4-vision`) |
| `vision_result` | JSONB | Raw AI response |
| `vision_context` | JSONB | Structured extracted data |
| `extracted_events` | JSONB | Events found by vision |
| `extracted_entities` | JSONB | Entities found by vision |
| `context_document` | TEXT | Assembled context for LLM |
| `event_type` | TEXT | Event category |
| `is_safe` | BOOLEAN | Content moderation passed? |
| `rejection_reason` | TEXT | Why rejected (if applicable) |

---

### `poster_drafts`

> **Upload drafts.** Saves user progress before submission.

**Written by:**
- `services/public-runtime/src/lib/api/drafts.ts` (frontend TypeScript)

**Read by:**
- `services/public-runtime/src/lib/api/drafts.ts`

**Columns:**

| Column | Type | Description |
|--------|------|-------------|
| `id` | UUID (PK) | Draft ID |
| `user_email` | VARCHAR(255) | Owner's email |
| `image_storage_path` | TEXT | Path in drafts bucket |
| `urls` | JSONB | User-provided URLs |
| `ticket_url` | TEXT | Ticket link |
| `location_hint` | TEXT | User-provided location |
| `extra_context` | TEXT | Additional info |
| `status` | VARCHAR(20) | Upload state: uploading, processing, ready, failed |
| `error_message` | TEXT | Last processing error (nullable) |
| `metadata` | JSONB | Processing output (AI-extracted fields, poster_url, etc.) |
| `created_at` | TIMESTAMPTZ | When draft created |
| `updated_at` | TIMESTAMPTZ | Last modification |

### `posters`

- Added column `published` (BOOLEAN, default TRUE) to gate visibility until user publishes from editor.

---

### `event_likes`

> **User saved events.** Tracks which events users have liked/saved.

**Written by:**
- `services/public-runtime/database.py`

**Read by:**
- `services/public-runtime/database.py`

**Columns:**

| Column | Type | Description |
|--------|------|-------------|
| `id` | UUID (PK) | Like record ID |
| `user_id` | UUID (FK) | Supabase auth user ID |
| `poster_id` | UUID (FK) | Which poster was liked |
| `created_at` | TIMESTAMPTZ | When liked |

---

### `user_profiles`

> **User accounts.** Extended profile data for authenticated users.

**Written by:**
- `services/public-runtime/database.py`

**Read by:**
- `services/public-runtime/database.py`

**Columns:**

| Column | Type | Description |
|--------|------|-------------|
| `id` | UUID (PK) | Matches Supabase auth.users.id |
| `email` | TEXT | User email |
| `display_name` | TEXT | Public name |
| `avatar_url` | TEXT | Profile picture URL |
| `onboarding_prompted_at` | TIMESTAMPTZ | When the onboarding modal was first shown |
| `created_at` | TIMESTAMPTZ | Account creation |
| `updated_at` | TIMESTAMPTZ | Last profile update |

---

### `api_call_metrics`

> **API cost tracking.** Every external API call is logged here.

**Written by:**
- `services/enrichment-worker/utils/cost_calculator.py`
- `apps/ingestion/core/combined_processor.py`

**Columns:**

| Column | Type | Description |
|--------|------|-------------|
| `id` | UUID (PK) | Metric record ID |
| `poster_id` | UUID (FK) | Which poster this was for |
| `run_id` | UUID | Processing run identifier |
| `stage` | TEXT | `vision`, `enrichment`, `compilation` |
| `provider` | TEXT | `openai`, `google`, `spotify`, etc. |
| `model` | TEXT | Specific model used |
| `tokens_input` | INTEGER | Input tokens consumed |
| `tokens_output` | INTEGER | Output tokens generated |
| `cost_usd` | NUMERIC | Cost in USD |
| `duration_ms` | NUMERIC | Call duration |
| `success` | BOOLEAN | Did call succeed? |
| `error_message` | TEXT | Error details if failed |

---

### `poster_costs`

> **Aggregated costs per poster.** Summary of all API costs.

**Written by:**
- `services/enrichment-worker/utils/cost_calculator.py`

**Columns:**

| Column | Type | Description |
|--------|------|-------------|
| `poster_id` | UUID (PK, FK) | One-to-one with posters |
| `total_cost_usd` | NUMERIC | Total cost |
| `llm_cost_usd` | NUMERIC | LLM API costs |
| `cse_cost_usd` | NUMERIC | Google Custom Search costs |
| `places_cost_usd` | NUMERIC | Google Places costs |
| `spotify_cost_usd` | NUMERIC | Spotify API costs (free) |
| `tokens_input_total` | INTEGER | Total input tokens |
| `tokens_output_total` | INTEGER | Total output tokens |

---

### `search_telemetry`

> **Product analytics (admin-only).** Anonymized product telemetry for audit/compliance.

**Written by:**
- `services/public-runtime/api/event_routes.py`

**Read by:**
- Admin tooling only (service role)

**Columns:**

| Column | Type | Description |
|--------|------|-------------|
| `id` | UUID (PK) | Telemetry record ID |
| `created_at` | TIMESTAMPTZ | When the event was recorded |
| `event_name` | TEXT | Event name (`search_submitted`, `event_viewed`, `event_liked`, etc.) |
| `route` | TEXT | Client route (path + hash) |
| `user_id` | UUID | Legacy/unused (no user association) |
| `anon_id` | TEXT | Anonymous client id (nullable; opt-in only) |
| `query` | TEXT | Search query text (opt-in only; empty for non-search events) |
| `results_count` | INTEGER | Number of results returned (search only) |
| `status` | TEXT | `success` or `error` (search only) |
| `error_message` | TEXT | Error details if failed (search only) |
| `timezone` | TEXT | Client timezone (opt-in only) |
| `device_type` | TEXT | Client device type (opt-in only) |
| `browser` | TEXT | Client browser label (opt-in only) |
| `language` | TEXT | Client language (opt-in only) |
| `location` | JSONB | Optional precise location (opt-in + location enabled) |
| `ip_region` | TEXT | IP-derived region (coarse) |
| `referrer` | TEXT | Document referrer (opt-in only) |
| `utm_source` | TEXT | UTM source (opt-in only) |
| `utm_medium` | TEXT | UTM medium (opt-in only) |
| `utm_campaign` | TEXT | UTM campaign (opt-in only) |
| `utm_term` | TEXT | UTM term (opt-in only) |
| `utm_content` | TEXT | UTM content (opt-in only) |
| `event_properties` | JSONB | Optional event metadata (opt-in only) |

---

### `telemetry_rollup_daily`

> **Daily telemetry rollups (admin-only).** Aggregated counts for dashboards.

**Written by:**
- Admin analytics sync (`services/admin-platform`) or `scripts/analytics/run_rollups.py`

**Read by:**
- Admin analytics API (service role)

**Columns:**

| Column | Type | Description |
|--------|------|-------------|
| `day` | DATE (PK) | UTC day for rollup |
| `active_users` | INTEGER | Distinct anon users per day |
| `searches` | INTEGER | Total searches per day |
| `views` | INTEGER | Total poster views per day |
| `likes` | INTEGER | Total likes per day |
| `uploads_completed` | INTEGER | Upload completions per day |
| `auth_completed` | INTEGER | Auth completions per day |
| `zero_result_searches` | INTEGER | Searches with zero results |
| `total_searches` | INTEGER | Total searches per day |
| `created_at` | TIMESTAMPTZ | Row creation timestamp |
| `updated_at` | TIMESTAMPTZ | Row update timestamp |

---

### `telemetry_rollup_top_queries_daily`

> **Top queries per day (admin-only).** Bounded to top N queries per day.

**Written by:**
- Admin analytics sync (`services/admin-platform`) or `scripts/analytics/run_rollups.py`

**Read by:**
- Admin analytics API (service role)

**Columns:**

| Column | Type | Description |
|--------|------|-------------|
| `day` | DATE | UTC day |
| `query` | TEXT | Search query |
| `search_count` | INTEGER | Total searches for query |
| `unique_searchers` | INTEGER | Distinct anon users |
| `created_at` | TIMESTAMPTZ | Row creation timestamp |

**Primary key:** `(day, query)`

---

### `telemetry_rollup_top_posters_weekly`

> **Top posters per week (admin-only).** Bounded to top N posters per week.

**Written by:**
- Admin analytics sync (`services/admin-platform`) or `scripts/analytics/run_rollups.py`

**Read by:**
- Admin analytics API (service role)

**Columns:**

| Column | Type | Description |
|--------|------|-------------|
| `week_start` | DATE | Monday UTC week start |
| `poster_id` | TEXT | Poster identifier |
| `views` | INTEGER | Total views |
| `likes` | INTEGER | Total likes |
| `unique_viewers` | INTEGER | Distinct anon viewers |
| `created_at` | TIMESTAMPTZ | Row creation timestamp |

**Primary key:** `(week_start, poster_id)`

---

### `telemetry_sync_state`

> **Analytics sync status (admin-only).** Tracks the last dashboard-triggered sync run.

**Written by:**
- `services/admin-platform` sync endpoints

**Read by:**
- Admin analytics UI (status banner)

**Columns:**

| Column | Type | Description |
|--------|------|-------------|
| `id` | INTEGER (PK) | Singleton row (always `1`) |
| `status` | TEXT | `idle`, `running`, `success`, `failed` |
| `started_at` | TIMESTAMPTZ | Sync start timestamp |
| `finished_at` | TIMESTAMPTZ | Sync finish timestamp |
| `last_success_at` | TIMESTAMPTZ | Last successful sync timestamp |
| `requested_by` | TEXT | Admin email who triggered sync |
| `error_message` | TEXT | Error message (if failed) |
| `rollup_result` | JSONB | Rollup job stats |
| `parquet_result` | JSONB | Deprecated legacy field retained for backward compatibility; not read/written by current admin analytics runtime |
| `updated_at` | TIMESTAMPTZ | Last update timestamp |

---

### `ops_sentry_project_stats_daily`

> **Daily Sentry project stats (admin-only).** Cached reliability counts per day.

**Written by:**
- Admin analytics ingest job (`services/admin-platform`)

**Read by:**
- Admin analytics API (service role)

**Columns:**

| Column | Type | Description |
|--------|------|-------------|
| `day` | DATE | UTC day |
| `project_slug` | TEXT | Sentry project slug |
| `error_events_count` | INTEGER | Total error events |
| `transaction_events_count` | INTEGER | Total transactions (optional) |
| `created_at` | TIMESTAMPTZ | Row creation timestamp |
| `updated_at` | TIMESTAMPTZ | Row update timestamp |

**Primary key:** `(day, project_slug)`

---

### `ops_sentry_top_issues_daily`

> **Daily Sentry top issues (admin-only).** Bounded list of top issues.

**Written by:**
- Admin analytics ingest job (`services/admin-platform`)

**Read by:**
- Admin analytics API (service role)

**Columns:**

| Column | Type | Description |
|--------|------|-------------|
| `day` | DATE | UTC day |
| `issue_id` | TEXT | Sentry issue id |
| `project_slug` | TEXT | Sentry project slug |
| `title` | TEXT | Issue title |
| `count` | INTEGER | Event count |
| `first_seen` | TIMESTAMPTZ | First seen timestamp |
| `last_seen` | TIMESTAMPTZ | Last seen timestamp |
| `is_unresolved` | BOOLEAN | True if unresolved |
| `created_at` | TIMESTAMPTZ | Row creation timestamp |
| `updated_at` | TIMESTAMPTZ | Row update timestamp |

**Primary key:** `(day, issue_id)`

---

### `finance_costs_daily`

> **Unified daily costs (admin-only).** Aggregated spend by vendor and service.

**Written by:**
- Admin analytics ingest job (`services/admin-platform`)

**Read by:**
- Admin analytics API (service role)

**Columns:**

| Column | Type | Description |
|--------|------|-------------|
| `day` | DATE | UTC day |
| `vendor` | TEXT | Vendor id (`gcp`, `openrouter`, etc.) |
| `service` | TEXT | Service identifier |
| `cost_usd` | NUMERIC | Total cost in USD |
| `currency` | TEXT | Currency code |
| `metadata` | JSONB | Optional metadata |
| `created_at` | TIMESTAMPTZ | Row creation timestamp |
| `updated_at` | TIMESTAMPTZ | Row update timestamp |

**Primary key:** `(day, vendor, service)`

---

### `finance_gcp_costs_daily`

> **Daily GCP billing rollups (admin-only).** Cached from BigQuery export.

**Written by:**
- Admin analytics ingest job (`services/admin-platform`)

**Read by:**
- Admin analytics API (service role)

**Columns:**

| Column | Type | Description |
|--------|------|-------------|
| `day` | DATE | UTC day |
| `gcp_service` | TEXT | GCP service name |
| `sku` | TEXT | Billing SKU |
| `project_id` | TEXT | GCP project id |
| `cost_usd` | NUMERIC | Cost in USD |
| `credits_usd` | NUMERIC | Credits in USD |
| `labels` | JSONB | Resource labels |
| `created_at` | TIMESTAMPTZ | Row creation timestamp |
| `updated_at` | TIMESTAMPTZ | Row update timestamp |

**Primary key:** `(day, gcp_service, sku, project_id)`

---

### `finance_openrouter_usage_daily`

> **Daily OpenRouter usage rollups (admin-only).** Derived from telemetry or OpenRouter activity API.

**Written by:**
- Admin analytics ingest job (`services/admin-platform`)

**Read by:**
- Admin analytics API (service role)

**Columns:**

| Column | Type | Description |
|--------|------|-------------|
| `day` | DATE | UTC day |
| `model` | TEXT | OpenRouter model name |
| `requests` | INTEGER | Request count |
| `prompt_tokens` | INTEGER | Prompt tokens |
| `completion_tokens` | INTEGER | Completion tokens |
| `total_tokens` | INTEGER | Total tokens |
| `cost_usd` | NUMERIC | Total cost in USD |
| `cache_hit_rate` | NUMERIC | Cache hit rate (0-1) |
| `created_at` | TIMESTAMPTZ | Row creation timestamp |
| `updated_at` | TIMESTAMPTZ | Row update timestamp |

**Primary key:** `(day, model)`

---

### `ga_daily_acquisition`

> **Daily GA4 acquisition rollups (admin-only).** Cached channel metrics.

**Written by:**
- Admin analytics ingest job (`services/admin-platform`)

**Read by:**
- Admin analytics API (service role)

**Columns:**

| Column | Type | Description |
|--------|------|-------------|
| `day` | DATE | UTC day |
| `source` | TEXT | Traffic source |
| `medium` | TEXT | Traffic medium |
| `campaign` | TEXT | Campaign name |
| `sessions` | INTEGER | Session count |
| `active_users` | INTEGER | Active user count |
| `new_users` | INTEGER | New users |
| `engaged_sessions` | INTEGER | Engaged sessions |
| `avg_session_duration` | NUMERIC | Avg session duration (seconds) |
| `created_at` | TIMESTAMPTZ | Row creation timestamp |
| `updated_at` | TIMESTAMPTZ | Row update timestamp |

**Primary key:** `(day, source, medium, campaign)`

---

### `ga_daily_geo_device`

> **Daily GA4 geo/device rollups (admin-only).** Cached geo + device segments.

**Written by:**
- Admin analytics ingest job (`services/admin-platform`)

**Read by:**
- Admin analytics API (service role)

**Columns:**

| Column | Type | Description |
|--------|------|-------------|
| `day` | DATE | UTC day |
| `country` | TEXT | Country |
| `region` | TEXT | Region |
| `device_category` | TEXT | Device category |
| `sessions` | INTEGER | Session count |
| `active_users` | INTEGER | Active users |
| `created_at` | TIMESTAMPTZ | Row creation timestamp |
| `updated_at` | TIMESTAMPTZ | Row update timestamp |

**Primary key:** `(day, country, region, device_category)`

---

### `consent_records`

> **Consent audit trail (admin-only).** Stores consent decisions for compliance.

**Written by:**
- `services/public-runtime/api/consent_routes.py`

**Read by:**
- Admin tooling only (service role)

**Columns:**

| Column | Type | Description |
|--------|------|-------------|
| `id` | UUID (PK) | Consent record ID |
| `created_at` | TIMESTAMPTZ | When consent was recorded |
| `token_hash` | TEXT | Hash of consent cookie token |
| `consent_version` | INTEGER | Consent schema version |
| `essential` | BOOLEAN | Essential storage flag (always true) |
| `analytics_level` | TEXT | `minimal`, `full`, or `none` |
| `location_enabled` | BOOLEAN | Precise location consent |
| `user_id` | UUID | Optional user id (if authenticated) |
| `ip_region` | TEXT | IP-derived region (coarse) |
| `user_agent` | TEXT | Client user-agent string |

---

### `entity_cache`

> **Entity lookup cache.** Avoids re-fetching known entities.

**Written by:**
- `services/enrichment-worker/services/entity_cache.py`

**Read by:**
- `services/enrichment-worker/services/entity_cache.py`

**Columns:**

| Column | Type | Description |
|--------|------|-------------|
| `id` | UUID (PK) | Cache entry ID |
| `normalized_name` | TEXT | Lowercase, normalized entity name |
| `entity_type` | TEXT | `performer`, `venue`, etc. |
| `region` | TEXT | Region code (e.g., `NL`) |
| `data` | JSONB | Cached enrichment data |
| `hit_count` | INTEGER | Times this cache was used |
| `created_at` | TIMESTAMPTZ | When cached |
| `last_enriched_at` | TIMESTAMPTZ | Last refresh |

**Unique constraint:** `(normalized_name, entity_type, region)`

---

### `event_types_registry`

> **Event type definitions.** Registry of event categories.

**Written by:**
- `services/enrichment-worker/services/vision_storage.py`

**Columns:**

| Column | Type | Description |
|--------|------|-------------|
| `event_type` | TEXT (PK) | Type identifier |
| `display_name` | TEXT | Human-readable name |
| `description` | TEXT | What this type means |
| `icon` | TEXT | Emoji or icon |
| `category` | TEXT | Grouping category |

---

## Storage Buckets

Defined in `platform/database/supabase/config.toml`:

### `posters`

> **Production poster images.** Final uploaded images.

- **Public:** Yes (images served directly)
- **Max size:** 10 MB
- **Allowed types:** PNG, JPEG, WebP, GIF
- **Written by:** Ingestion service
- **Path format:** `{poster_id}.{ext}`

### `drafts`

> **Draft images.** Temporary storage before submission.

- **Public:** No (signed URLs for preview)
- **Max size:** 10 MB
- **Allowed types:** PNG, JPEG, WebP, GIF
- **Written by:** Frontend (user upload)
- **Path format:** `{user_id}/{timestamp}-{filename}`
- **Cleanup:** Deleted when draft is submitted or deleted

### `user-avatars`

> **User profile avatars.** Private avatar uploads served via signed URLs.

- **Public:** No (signed URLs only)
- **Max size:** 5 MB
- **Allowed types:** PNG, JPEG, WebP
- **Written by:** Frontend (via backend upload)
- **Path format:** `avatars/{user_id}/{uuid}.jpg`

### Storage Policies

Storage uses RLS on `storage.objects`. Backend services use service_role which bypasses RLS.

| Policy | Operation | Buckets | Access |
|--------|-----------|---------|--------|
| `Allow public read` | SELECT | posters | Anyone can read/download files |
| `Users can view own draft files` | SELECT | drafts | Authenticated users (own folder) |
| `Users can upload own draft files` | INSERT | drafts | Authenticated users (own folder) |
| `Users can update own draft files` | UPDATE | drafts | Authenticated users (own folder) |
| `Users can delete own draft files` | DELETE | drafts | Authenticated users (own folder) |
| `Users can view own avatar files` | SELECT | user-avatars | Authenticated users (own folder) |
| `Users can upload own avatar files` | INSERT | user-avatars | Authenticated users (own folder) |
| `Users can update own avatar files` | UPDATE | user-avatars | Authenticated users (own folder) |
| `Users can delete own avatar files` | DELETE | user-avatars | Authenticated users (own folder) |

**Write access:** Posters are written by backend services (service_role). Draft uploads/deletes require authenticated users and owner-scoped storage policies.

---

## Row Level Security (RLS)

All tables have RLS enabled. Policies control who can read/write.

### Public Read Access

These tables allow anyone to read:
- `posters` (only where status = 'enriched' or 'compiled')
- `events` (all)
- `entities` (all)
- `vision_analysis` (all)

### Service Role Access

Backend services use the Supabase service role (bypasses RLS). We intentionally do **not**
maintain permissive "Service can ..." policies. Client roles (anon/authenticated) have
INSERT/UPDATE/DELETE revoked on internal tables:
- `posters`, `events`, `entities`, `vision_analysis`
- `api_call_metrics`, `poster_costs`
- `entity_cache`, `event_types_registry`

### User-Scoped Access

Users can only access their own data:

| Table | User Access |
|-------|-------------|
| `poster_drafts` | Own drafts only (matched by email) |
| `event_likes` | Own likes only (matched by user_id) |
| `user_profiles` | Own profile only (matched by id) |

### Admin-Only Access

These tables have RLS enabled but no public policies; service_role access only:
- `search_telemetry`
- `telemetry_rollup_daily`
- `telemetry_rollup_top_queries_daily`
- `telemetry_rollup_top_posters_weekly`
- `telemetry_sync_state`
- `ops_sentry_project_stats_daily`
- `ops_sentry_top_issues_daily`
- `finance_costs_daily`
- `finance_gcp_costs_daily`
- `finance_openrouter_usage_daily`
- `ga_daily_acquisition`
- `ga_daily_geo_device`
- `consent_records`

**Example Policy:**
```sql
CREATE POLICY "Users can view own drafts" ON poster_drafts
  FOR SELECT USING (auth.jwt() ->> 'email' = user_email);
```

---

## Data Lifecycle

### How Long Data Stays

| Table | Retention | Cleanup Method |
|-------|-----------|----------------|
| `posters` | Forever | Manual deletion only |
| `events` | Forever | Cascade deleted with poster |
| `entities` | Forever | Cascade deleted with poster |
| `vision_analysis` | Forever | Cascade deleted with poster |
| `poster_drafts` | Until submitted/deleted | User action or 30-day cleanup |
| `event_likes` | Forever | User can unlike |
| `user_profiles` | Forever | User-managed profile updates |
| `api_call_metrics` | Forever | Could add archival |
| `search_telemetry` | 90 days (raw) | Scheduled purge + manual deletion |
| `telemetry_rollup_daily` | 12 months | Dashboard sync refresh |
| `telemetry_rollup_top_queries_daily` | 12 months | Dashboard sync refresh |
| `telemetry_rollup_top_posters_weekly` | 12 months | Dashboard sync refresh |
| `telemetry_sync_state` | Latest only | Overwritten on each sync |
| `ops_sentry_project_stats_daily` | 12 months | External ingest refresh |
| `ops_sentry_top_issues_daily` | 12 months | External ingest refresh |
| `finance_costs_daily` | 12 months | External ingest refresh |
| `finance_gcp_costs_daily` | 12 months | External ingest refresh |
| `finance_openrouter_usage_daily` | 12 months | External ingest refresh |
| `ga_daily_acquisition` | 12 months | External ingest refresh |
| `ga_daily_geo_device` | 12 months | External ingest refresh |
| `consent_records` | Forever (audit) | Manual deletion only |
| `entity_cache` | Refreshed periodically | Based on `last_enriched_at` |

### Cascade Deletes

When a poster is deleted, these are automatically deleted:
- All `events` for that poster
- All `entities` for that poster
- The `vision_analysis` record
- All `api_call_metrics` for that poster
- The `poster_costs` record
- All `event_likes` for that poster

### Cleanup Scripts

- `scripts/db/cleanup_past_events.py` - Remove old events
- `scripts/db/delete_event_by_slug.py` - Delete specific event
- `scripts/db/clean_database.py` - Full cleanup (development only)

---

## Setting Up a New Database

### Option 1: Using Supabase CLI (Recommended)

```bash
# 1. Create a new Supabase project
supabase projects create my-project --org-id <org-id> --region eu-west-1

# 2. Link to it
supabase link --project-ref <project-ref>

# 3. Push the schema
supabase db push

# 4. Get credentials
supabase status
```

### Option 2: Manual Setup

1. Create project at https://supabase.com/dashboard
2. Apply the database migrations:
   - Local dev: `supabase db push --local`
   - Remote project: `supabase db push --linked` (after `supabase link`)
3. Configure storage buckets in dashboard
4. Set up auth providers (Google OAuth)

### Required Environment Variables

```bash
SUPABASE_URL=https://<project-ref>.supabase.co
SUPABASE_PUBLISHABLE_KEY=eyJ...   # Public key (safe for frontend)
SUPABASE_SECRET_KEY=eyJ...        # Secret key (backend only!)
SUPABASE_DATABASE_URL=postgresql://postgres.[project-ref]:[password]@aws-0-[region].pooler.supabase.com:6543/postgres
```

**Note:** Use the pooler connection (port 6543) for serverless/CI environments.

---

## Appendix: Extensions

The database uses these PostgreSQL extensions:

| Extension | Schema | Purpose |
|-----------|--------|---------|
| `uuid-ossp` | public | UUID generation |
| `vector` | extensions | Legacy vector support (currently unused by runtime) |
| `pg_graphql` | graphql | GraphQL API (Supabase managed) |
| `pgcrypto` | extensions | Cryptographic functions |
| `pg_trgm` | extensions | Trigram similarity + indexes for typo/prefix matching |
| `unaccent` | extensions | Accent folding for more forgiving search UX |

**Note:** The `vector` extension is installed in the `extensions` schema (not `public`) per Supabase security best practices.
**Note:** `public.immutable_unaccent(text)` is an immutable wrapper over `extensions.unaccent(text)` so we can safely create expression indexes (required by Postgres).

---

## Appendix: Indexes

Key indexes for query performance:

| Index | Table | Columns | Purpose |
|-------|-------|---------|---------|
| `idx_posters_status` | posters | status | Filter by processing status |
| `idx_posters_search_blob` | posters | search_blob (GIN) | Full-text search |
| `idx_posters_search_tsv` | posters | search_tsv (GIN) | Fast full-text search on generated TSVECTOR |
| `idx_posters_search_tsv_simple` | posters | search_tsv_simple (GIN) | Language-agnostic full-text search on generated TSVECTOR (`simple` config) |
| `idx_posters_search_tsv_simple_unaccent` | posters | search_tsv_simple_unaccent (GIN) | Language-agnostic full-text search with accent folding (`unaccent`) |
| `idx_posters_search_blob_venue_city_lower` | posters | LOWER(search_blob->>'venue_city') | Case-insensitive city filter |
| `idx_posters_search_blob_event_type_lower` | posters | LOWER(search_blob->>'event_type') | Case-insensitive event type filter |
| `idx_posters_search_blob_venue_name_lower` | posters | LOWER(search_blob->>'venue_name') | Case-insensitive venue filter |
| `idx_posters_search_blob_title_trgm` | posters | LOWER(search_blob->>'title') (GIN trgm) | Typo/prefix tolerance on title |
| `idx_posters_search_blob_venue_city_trgm` | posters | LOWER(search_blob->>'venue_city') (GIN trgm) | Typo/prefix tolerance on city |
| `idx_posters_search_blob_venue_name_trgm` | posters | LOWER(search_blob->>'venue_name') (GIN trgm) | Typo/prefix tolerance on venue |
| `idx_posters_search_blob_title_unaccent_trgm` | posters | immutable_unaccent(COALESCE(LOWER(search_blob->>'title'), '')) (GIN trgm) | Typo/prefix tolerance on title (accent-insensitive) |
| `idx_posters_search_blob_venue_city_unaccent_trgm` | posters | immutable_unaccent(COALESCE(LOWER(search_blob->>'venue_city'), '')) (GIN trgm) | Typo/prefix tolerance on city (accent-insensitive) |
| `idx_posters_search_blob_venue_name_unaccent_trgm` | posters | immutable_unaccent(COALESCE(LOWER(search_blob->>'venue_name'), '')) (GIN trgm) | Typo/prefix tolerance on venue (accent-insensitive) |
| `idx_events_poster_id` | events | poster_id | Join with posters |
| `idx_events_event_datetime` | events | event_datetime | Structured dedupe datetime filter |
| `idx_events_event_page_url_lower` | events | LOWER(event_page_url) | Structured dedupe URL exact-match candidate filter |
| `idx_events_title_unaccent_trgm` | events | immutable_unaccent(LOWER(title)) (GIN trgm) | Structured dedupe title typo-tolerant matching |
| `idx_events_location_unaccent_trgm` | events | immutable_unaccent(LOWER(location)) (GIN trgm) | Structured dedupe venue/location typo-tolerant matching |
| `idx_entities_poster_id` | entities | poster_id | Join with posters |
| `idx_posters_ticketing_url_lower` | posters | LOWER(ticketing_url) | Structured dedupe ticket URL exact-match filter |
| `idx_posters_location_hint_unaccent_trgm` | posters | immutable_unaccent(LOWER(location_hint)) (GIN trgm) | Structured dedupe location-hint fuzzy matching |
| `idx_posters_user_provided_urls_gin` | posters | user_provided_urls (GIN) | Structured dedupe URL overlap checks |
| `idx_entity_cache_lookup` | entity_cache | normalized_name, entity_type, region | Cache lookups |
| `idx_search_telemetry_created_at` | search_telemetry | created_at | Admin queries by time |
| `idx_search_telemetry_user_id` | search_telemetry | user_id | Legacy (unused) |
| `idx_search_telemetry_anon_id` | search_telemetry | anon_id | Anonymous telemetry |
| `idx_search_telemetry_event_name` | search_telemetry | event_name | Rollups by event type |
| `idx_consent_records_created_at` | consent_records | created_at | Audit timeline queries |
| `idx_consent_records_user_id` | consent_records | user_id | Lookup by user |

---

*This documentation is maintained in `platform/database/supabase/DATABASE.md`. Schema changes should be captured as new SQL migrations under `platform/database/supabase/migrations/`.*

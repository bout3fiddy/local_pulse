# Local Pulse Database Documentation

> **Data Dictionary** for the Local Pulse event poster platform.
> Last updated: 2026-03-12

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

Local Pulse uses **PostgreSQL** as its database. Production currently runs on Railway Postgres, and local development uses the repo's Docker-backed Postgres stack.

### Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                         LOCAL PULSE                                  │
├─────────────────────────────────────────────────────────────────────┤
│                                                                      │
│   ┌─────────────────┐      ┌─────────────────┐                     │
│   │  localpulse CLI │─────▶│   frontend svc  │                     │
│   │  / SPA draft UI │      │ (Hono + Bun API │                     │
│   └─────────────────┘      │  + SolidJS SPA) │                     │
│                             └────────┬────────┘                     │
│                                      │                              │
│                                      ▼                              │
│   ┌─────────────────────────────────────────────────────┐          │
│   │                  Railway Postgres                    │          │
│   │  ┌─────────┐ ┌────────┐ ┌──────────┐ ┌───────────┐ │          │
│   │  │ posters │ │ events │ │ entities │ │poster_media│ │          │
│   │  └─────────┘ └────────┘ └──────────┘ └───────────┘ │          │
│   └─────────────────────────────────────────────────────┘          │
│                                      │                              │
│                                      ▼                              │
│                             ┌─────────────────┐                     │
│                             │ Cloudflare R2   │                     │
│                             │ poster media    │                     │
│                             └─────────────────┘                     │
│                                                                      │
└─────────────────────────────────────────────────────────────────────┘
```

### Services

| Service | Location | Purpose | Database Access |
|---------|----------|---------|-----------------|
| **Frontend** | `services/public-runtime/` + `services/backend/` | SPA + API + publish pipeline + MCP | READ/WRITE: all tables |
| **pg-backup** | `platform/infra/deploy/dockerfiles/Dockerfile.pgbackup` | Nightly pg_dump to R2 | READ: pg_dump |

---

## Data Flow

```
USER / CLI POSTS EVENT JSON + POSTER
         │
         ▼
┌─────────────────────────────────────────────────────────────┐
│ 1. CREATE DRAFT                                              │
│    - POST /api/drafts with structured event JSON             │
│    - Row created in `poster_drafts` (status: uploading)      │
└─────────────────────────────────────────────────────────────┘
         │
         ▼
┌─────────────────────────────────────────────────────────────┐
│ 2. ATTACH MEDIA                                              │
│    - POST /api/drafts/:id/media                              │
│    - Poster + media uploaded to R2, rows in                  │
│      `poster_draft_media`                                    │
└─────────────────────────────────────────────────────────────┘
         │
         ▼
┌─────────────────────────────────────────────────────────────┐
│ 3. PUBLISH (synchronous)                                     │
│    - POST /api/drafts/:id/publish                            │
│    - PublishService: metadata-first dedupe →                 │
│      INSERT into `posters`, `events`, `entities`,            │
│      `poster_media`, `search_blob`                           │
│    - Written by: services/backend/src/services/publish/      │
└─────────────────────────────────────────────────────────────┘
         │
         ▼
┌─────────────────────────────────────────────────────────────┐
│ 4. FRONTEND DISPLAYS                                         │
│    - Reads from posters, events, entities, poster_media      │
│    - User can like events → `event_likes`                    │
│    - User can save drafts → `poster_drafts`                  │
│    - Read by: services/backend/src/routes/ + services/       │
└─────────────────────────────────────────────────────────────┘
```

---

## Quick Reference

### Tables Summary

| Table | Purpose | Written By | Read By |
|-------|---------|------------|---------|
| `posters` | Main poster records | publish path | read surface |
| `events` | Event rows | publish path, edit path | read surface |
| `entities` | Artists, venues, promoters | publish path, edit path | read surface |
| `poster_media` | Poster images + video media | publish path | read surface |
| `poster_drafts` | User upload drafts | draft CRUD | draft CRUD + publish |
| `event_likes` | User saved events | likes path | profile, detail |
| `user_profiles` | User accounts | profile path | most routes |
| `mcp_api_tokens` | CLI / MCP token hashes | CLI-token admin | auth middleware |

**Notes:**
- Artist/illustrator attribution is not stored in a dedicated table.
- Cost-tracking tables and admin observability rollups were retired by `20260312130000_drop_cost_and_stale_observability_rollups.sql`.

### Foreign Key Relationships

```
posters (poster_id)
    │
    ├──── events.poster_id
    ├──── entities.poster_id
    ├──── vision_analysis.poster_id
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
- `services/backend/src/services/publish/` — creates the poster + event rows at publish time, including `search_blob`.
- `services/backend/src/routes/edit/` — updates ticketing_url + chained `jsonb_set` on `search_blob` via PATCH.

**Read by:**
- `services/backend/src/services/events/` + `src/routes/events.ts` — public read surface.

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
| `compiled_pulse_script` | TEXT | Final markdown summary (archive, see copywriter_version) |
| `copywriter_version` | TEXT | `NULL` = legacy markdown, `structured_v1` = new structured output |
| `search_blob` | JSONB | Searchable metadata for landing page |
| `search_tsv` | TSVECTOR | Generated full-text search vector for `search_blob.full_text` |
| `search_tsv_simple` | TSVECTOR | Generated language-agnostic full-text search vector for `search_blob.full_text` (`simple` config) |
| `search_tsv_simple_unaccent` | TSVECTOR | Generated language-agnostic full-text search vector for `search_blob.full_text` with accent folding (`unaccent`) |
| `uploaded_by` | VARCHAR(255) | User email who uploaded |
| `created_at` | TIMESTAMPTZ | Upload time |
| `enriched_at` | TIMESTAMPTZ | When enrichment completed |
| `compiled_at` | TIMESTAMP | When compilation completed |

**Notes:**
- Summary HTML is not stored in the database; the UI derives summaries from structured event fields.

**Status Values:**
- `pending_enrichment` - Just uploaded, waiting for processing
- `enriched` - AI processing complete
- `compiled` - Copywriter output generated, ready to display
- `failed` - Processing failed (see `failed_reason`)

---

### `events`

> **Extracted event data.** One poster can have multiple events (recurring, multi-day).

**Written by:**

**Read by:**
- `services/backend/src/` — backend TS handlers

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
| `description_paragraphs` | TEXT[] | Additional about-section paragraphs after the hook |
| `genre_tags` | TEXT[] | Genre tags (e.g., `techno`, `house`) |
| `vibe_tags` | TEXT[] | Vibe/mood tags (e.g., `underground`, `intimate`) |
| `type_tags` | TEXT[] | Event type tags (e.g., `club night`, `festival`) |
| `lineup_text` | TEXT | Formatted lineup text |
| `embed_urls` | JSONB | Embed URLs with platform and context metadata |

---

### `entities`

> **Extracted entities.** Artists, venues, promoters, etc.

**Written by:**

**Read by:**
- `services/backend/src/` — backend TS handlers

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
| `urls` | JSONB | Curated display links (bandcamp, website, etc.) |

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

**Read by:**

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
- `services/backend/src/` — backend TS handlers

**Read by:**
- `services/backend/src/` — backend TS handlers

**Columns:**

| Column | Type | Description |
|--------|------|-------------|
| `id` | UUID (PK) | Like record ID |
| `user_id` | UUID (FK) | Current authenticated user ID |
| `poster_id` | UUID (FK) | Which poster was liked |
| `created_at` | TIMESTAMPTZ | When liked |

---

### `user_profiles`

> **User accounts.** Extended profile data for authenticated users.

**Written by:**
- `services/backend/src/` — backend TS handlers

**Read by:**
- `services/backend/src/` — backend TS handlers

**Columns:**

| Column | Type | Description |
|--------|------|-------------|
| `id` | UUID (PK) | Canonical application user id |
| `email` | TEXT | User email |
| `display_name` | TEXT | Public name |
| `avatar_url` | TEXT | Profile picture URL |
| `onboarding_prompted_at` | TIMESTAMPTZ | When the onboarding modal was first shown |
| `created_at` | TIMESTAMPTZ | Account creation |
| `updated_at` | TIMESTAMPTZ | Last profile update |

---

### `daily_counts`

Anonymous totals written by `POST /api/count` and the `.ics` feeds. One row per
day (Europe/Amsterdam), action, city and source; nothing about individual visitors.
Read it with `cd services/backend && bun run counts --days 28`.

| Column | Type | Description |
|--------|------|-------------|
| `day` | DATE | Day in Europe/Amsterdam |
| `action` | TEXT | `visit`, `event_view`, `ticket_click`, `calendar_save` or `feed_fetch` |
| `city` | TEXT | City slug, or empty when the page has no city |
| `source` | TEXT | `?via=` or `utm_source` tag, else the referring host, else `direct` |
| `total` | INTEGER | How often it happened |

---

### Retired analytics and cost tables

The following historical tables are no longer part of the supported schema:

- `search_telemetry`
- `telemetry_rollup_daily`
- `telemetry_rollup_top_queries_daily`
- `telemetry_rollup_top_posters_weekly`
- `telemetry_sync_state`
- `ga_daily_acquisition`
- `ga_daily_geo_device`
- `consent_records`
- `api_call_metrics`
- `poster_costs`
- `ops_sentry_project_stats_daily`
- `ops_sentry_top_issues_daily`
- `finance_costs_daily`
- `finance_gcp_costs_daily`
- `finance_openrouter_usage_daily`

Historical migrations remain in `platform/database/postgres/migrations/` for checksum compatibility. Fresh environments may create some of these tables while replaying old migrations, but the current schema head retires them via:

- `20260312110000_drop_retired_telemetry_and_consent_tables.sql`
- `20260312130000_drop_cost_and_stale_observability_rollups.sql`

---

### `entity_cache`

> **Entity lookup cache.** Avoids re-fetching known entities.

**Written by:**

**Read by:**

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

Defined in `platform/database/postgres/config.toml`:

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

Backend services use privileged database access from the runtime environment. We intentionally do **not**
maintain permissive "Service can ..." policies. Client roles (anon/authenticated) have
INSERT/UPDATE/DELETE revoked on internal tables:
- `posters`, `events`, `entities`, `vision_analysis`
- `entity_cache`, `event_types_registry`

### User-Scoped Access

Users can only access their own data:

| Table | User Access |
|-------|-------------|
| `poster_drafts` | Own drafts only (matched by email) |
| `event_likes` | Own likes only (matched by user_id) |
| `user_profiles` | Own profile only (matched by id) |

### Admin-Only Access

The historical admin observability rollups were removed from the supported schema by `20260312130000_drop_cost_and_stale_observability_rollups.sql`. Any new admin-only reporting tables should be documented here only after they are part of the active schema head.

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
| `entity_cache` | Refreshed periodically | Based on `last_enriched_at` |

### Cascade Deletes

When a poster is deleted, these are automatically deleted:
- All `events` for that poster
- All `entities` for that poster
- The `vision_analysis` record
- All `event_likes` for that poster

### Cleanup

Past events can be deleted via `DELETE /api/poster/{id}` through the backend
edit surface (`services/backend/src/routes/edit/delete.ts`). There are no
repo-local cleanup scripts — use the API or direct SQL against Postgres-DMF1.

---

## Setting Up a New Database

### Option 1: Local repo stack

```bash
./scripts/local/start.sh
```

This boots the local Docker services, exports the local `DATABASE_URL`, and starts the frontend runtime which applies startup migrations on boot.

### Option 2: Manual PostgreSQL setup

1. Provision a PostgreSQL database with the required extensions.
2. Apply the SQL migrations under `platform/database/postgres/migrations/` in order.
3. Point the runtime at that database with `DATABASE_URL`.
4. Start the frontend runtime; it applies startup migrations on boot before serving traffic.

### Required Environment Variables

```bash
DATABASE_URL=postgresql://user:password@host:5432/localpulse
```

For production observability, prefer entering via the Railway production DB context first and treat any ambient shell `DATABASE_URL` as untrusted until it is validated against the Local Pulse app tables.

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
| `unaccent` | public | Accent folding for more forgiving search UX |

**Note:** The `vector` extension is installed in the `extensions` schema (not `public`) per Supabase security best practices.
**Note:** `public.immutable_unaccent(text)` is an immutable wrapper over `public.unaccent(text)` so we can safely create expression indexes (required by Postgres).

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

---

*This documentation is maintained in `platform/database/postgres/DATABASE.md`. Schema changes should be captured as new SQL migrations under `platform/database/postgres/migrations/`.*

# Agentic Gateway (admin-only)

This folder is intentionally self-contained.

It adds deterministic entrypoints that let a local agentic runner (Gemini Interactions / Takopi / CLI)
**write directly into the LocalPulse DB** without invoking the production/static enrichment pipeline.

## What this is for

- You (admin) want frictionless ingestion: **upload a poster image and the agent does everything else**.
- You **do not want destructive changes** to the production/static pipeline.
- This gateway lives alongside the static pipeline and only exposes:
  - `create-poster`: insert poster + media (no enrichment trigger)
  - `apply`: apply a single JSON packet containing enrichment + compilation results
  - helpers: `scrape-websites`, `build-context`, `update-context`, `validate-pulse`
  - enrichment helper: `enrich-entities` (Spotify/SoundCloud + non-music providers, no DB writes)
  - metadata helper: `event-types`

## Components

- **Python gateway CLI** (`apps/agentic_gateway/cli.py`) for deterministic DB writes and helpers.
- **Agent runner** (`apps/agentic_gateway/agent`) that orchestrates Gemini Interactions + tool calls.

## Layout

- `gateway/` — core gateway operations (create/apply/scrape/context/enrich/validate).
- `storage/` — DB pools + entity storage helpers.
- `models/` — Pydantic schemas for gateway payloads.
- `util/` — shared utilities (errors, JSON helpers).
- `agent/` — TypeScript orchestrator + tools (Gemini Interactions).
- `docs/` — integration notes.

## Prerequisites

- **Python 3.12 + uv** (repo uses `uv.lock`).
- **Bun** for the agent runner.
- **Postgres** for `DATABASE_URL` (local or prod).
- **Model service** for embeddings (Local Pulse model service).
- **Storage backend** (local filesystem, Supabase Storage, or GCS).

## Environment variables

### Required (agent runner)

- `GEMINI_API_KEY` — Gemini API key.
- `ADMIN_EMAIL` — poster ownership (used by agent runner).

Optional agent runner overrides:
- `GEMINI_MODEL` (default: `gemini-3-flash-preview`)
- `GEMINI_MAX_STEPS` / `AGENTIC_MAX_STEPS`
- `DEFAULT_REGION`

### Required (gateway create/apply)

- `DATABASE_URL` — Postgres connection string (or pass `--database-url`).
- `MODEL_SERVICE_URL` — embeddings endpoint (default local is typically `http://localhost:8082` if using repo scripts).

### Storage backend selection

The storage backend is auto-selected in this order:
1. `LOCAL_MODE=true` → local filesystem storage
2. `SUPABASE_STORAGE_BUCKET` set → Supabase Storage
3. `GCS_BUCKET_NAME` set → Google Cloud Storage
4. default → local filesystem storage

Common storage variables:
- `POSTER_STORAGE_DIR` or `STORAGE_DIR` — local storage path (when using local storage)
- `SUPABASE_URL`, `SUPABASE_SECRET_KEY`, `SUPABASE_STORAGE_BUCKET`
- `GCS_BUCKET_NAME` (+ standard GCP auth, e.g. `GOOGLE_APPLICATION_CREDENTIALS`)

### Optional enrichment + scraping

- `SPOTIFY_CLIENT_ID`, `SPOTIFY_CLIENT_SECRET`
- `SOUNDCLOUD_CLIENT_ID`, `SOUNDCLOUD_CLIENT_SECRET`
- `OPENROUTER_API_KEY` — required for `scrape-websites` LLM summarization and matcher gate
- `MATCHER_MODEL` — enables entity matcher gate (OpenRouter)
- `ALLOW_LOCAL_URLS=true` — allow localhost/LAN URL scraping in local mode

## Setup

```bash
# Python deps
uv sync

# Agent runner deps
cd apps/agentic_gateway/agent
bun install
```

## Quickstart (agent runner)

Prepare (no DB writes, produces quality report):

```bash
cd apps/agentic_gateway/agent
bun run ingest:prepare -- \
  --image ../../../../incoming/poster.jpg \
  --admin-email you@example.com
```

Apply to DB after review:

```bash
cd apps/agentic_gateway/agent
bun run ingest:apply -- <run_id> --db local
```

Watch incoming folder:

```bash
cd apps/agentic_gateway/agent
bun run watch:incoming -- --dir ../../../../incoming
```

## Quickstart (manual gateway)

```bash
# 1) create poster row + primary media
uv run python -m apps.agentic_gateway.cli create-poster \
  --image ./poster.jpg \
  --uploaded-by you@example.com

# 2) apply an AgenticPacket
uv run python -m apps.agentic_gateway.cli apply --packet ./packet.json
```

## Commands

### `create-poster`
- Inserts:
  - `posters` row (embedding, hashes, uploaded_by)
  - `poster_media` row (primary image)
- Optional metadata flags: `--user-urls`, `--location-hint`, `--venue-place-id`, `--extra-context`, `--ticketing-url`, `--vision-model`

### `apply`
Applies a single idempotent `AgenticPacket` to DB:
- `posters`: patch website_url, ticketing_url, venue_data, region, extra_context, published, ...
- `vision_analysis`: upsert raw vision_result + context_document
- `events`: replace all events for this poster
- `entities`: replace all entities for this poster
- `compiled_pulse_script` + derived `search_blob`: validated + stored, status set to `compiled`

### `scrape-websites`
Batch scrape URLs and synthesize a summary + structured content (mirrors static pre-enrichment scraping behavior).

### `build-context`
Builds a canonical `context_document` using the same context builder as production.

### `update-context`
Appends Spotify/SoundCloud enrichment sections + headliner info to a context document.

### `validate-pulse`
Sanitizes and extracts a `search_blob` using the same logic as production.

### `enrich-entities`
Enriches top entities using Spotify/SoundCloud APIs plus non-music providers (no DB writes). Intended for agentic prepare.
Use `--use-db-cache` with `--database-url` to enable DB-backed entity_cache (apply-mode parity).

### `event-types`
Returns known event types from `vision_analysis` to support dynamic prompt injection.

## JSON schema

See `apps/agentic_gateway/models/schemas.py`.

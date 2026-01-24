# Agentic Gateway (admin-only)

This folder is intentionally self-contained.

It adds deterministic entrypoints that let a local agentic runner (Claude Code / AI SDK / Takopi)
**write directly into the LocalPulse DB** without invoking the production/static enrichment pipeline.

## What this is for

- You (admin) want frictionless ingestion: **upload a poster image and the agent does everything else**.
- You **do not want destructive changes** to the production/static pipeline.
- This gateway lives alongside the static pipeline and only exposes:
  - `create-poster`: insert poster + media (no enrichment trigger)
  - `apply`: apply a single JSON packet containing enrichment + compilation results
  - helpers: `scrape-url`, `validate-pulse`, `get-bundle`
  - enrichment helper: `enrich-entities` (Spotify/SoundCloud, no DB writes)

## Quickstart (manual)

```bash
# 1) create poster row + primary media
python -m apps.agentic_gateway.cli create-poster \
  --image ./poster.jpg \
  --uploaded-by you@example.com

# 2) later (from your agent runner): apply an AgenticPacket
python -m apps.agentic_gateway.cli apply --packet ./packet.json
```

## Commands

### `create-poster`
- Inserts:
  - `posters` row (embedding, hashes, uploaded_by)
  - `poster_media` row (primary image)

### `apply`
Applies a single idempotent `AgenticPacket` to DB:
- `posters`: patch website_url, ticketing_url, venue_data, region, extra_context, published, ...
- `vision_analysis`: upsert raw vision_result + context_document
- `events`: replace all events for this poster
- `entities`: replace all entities for this poster
- `compiled_pulse_script` + derived `search_blob`: validated + stored, status set to `compiled`

### `scrape-url`
Uses the same deterministic extractor used by the static pipeline to fetch a URL and return a compact excerpt + structured hints.

### `validate-pulse`
Sanitizes and extracts a `search_blob` using the same logic as production.

### `enrich-entities`
Enriches top entities using Spotify/SoundCloud APIs (no DB writes). Intended for agentic prepare.

## JSON schema

See `apps/agentic_gateway/schemas.py`.

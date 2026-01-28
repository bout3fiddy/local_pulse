# Agentic Gateway

This folder is intentionally self-contained. It provides the **agentic input layer**
for Local Pulse: search-backed, extension-driven ingestion that feeds the **existing
static pipeline** unchanged.

## What this is for

- Extension-first ingestion: **poster image + Instagram metadata → draft ready for review**.
- Keep the static pipeline stable while automating user inputs (event URL, ticketing, entity sites).
- Generate run artifacts (queries, candidates, evidence) for debugging and tuning.

Primary entrypoint:
- **Agentic API service** (`apps/agentic_gateway/main.py`) with `/api/agentic/ingest`.

## Components

- **Agentic API service** (`apps/agentic_gateway/main.py`) for extension ingestion.
- **Agent runtime scaffold** (`apps/agentic_gateway/agent`) for pi-agent-core tools + event normalization.
- **Search utilities** (`apps/agentic_gateway/search`) for Exa search + evidence.
- **Gateway helpers** (`apps/agentic_gateway/gateway`) for input synthesis and scraping.
- **Legacy CLI** (`apps/agentic_gateway/cli.py`) for helper utilities (deprecated; use `/api/agentic/ingest`).

## Layout

- `gateway/` — core gateway operations (input synthesis, scraping, context helpers).
- `storage/` — DB pools + entity storage helpers.
- `models/` — Pydantic schemas for gateway payloads.
- `util/` — shared utilities (errors, JSON helpers).
- `docs/` — integration notes (if present).

## Prerequisites

- **Python 3.12 + uv** (repo uses `uv.lock`).
- **Ingestion API** reachable at `settings.ingestion_api_url`.
- **Supabase JWT** from the web app for authenticated uploads.
- **EXA_API_KEY** for search (required).
- **OPENROUTER_LOCAL_AGENT_KEY** for the pi agent runtime (required for agentic mode).

## Environment variables

Required:
- `EXA_API_KEY` — Exa Search + Contents (search input automation).
- `OPENROUTER_LOCAL_AGENT_KEY` — OpenRouter key used by the pi agent runtime.

Optional:
- `ALLOW_LOCAL_URLS=true` — allow localhost/LAN URL scraping in local mode.
- `PI_PROVIDER`, `PI_MODEL`, `PI_THINKING_LEVEL`, `PI_AGENT_BIN`, `PI_AGENT_SCRIPT`,
  `PI_AGENT_TIMEOUT_SECONDS` — override agent runtime defaults (defaults live in
  `apps/agentic_gateway/settings.py`).

Non-secret defaults (region, result counts, livecrawl, etc.) live in
`apps/agentic_gateway/settings.py` to avoid env fatigue.

## Setup

```bash
# Python deps
uv sync
```

## Quickstart (agentic API)

```bash
# Run the agentic gateway service
uv run uvicorn apps.agentic_gateway.main:app --reload --port 8003
```

Then POST to `/api/agentic/ingest` with a Supabase JWT and a poster image.

Run event stream:
- SSE: `/api/agentic/runs/{run_id}/events`
- Websocket (optional): `/api/agentic/runs/{run_id}/events/ws?token=...`

## Legacy CLI (Deprecated)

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

### `search-exa`
Runs Exa search and returns normalized candidates (used by the agent runtime tool registry).

### `rank-candidates`
Scores candidates against a search context and returns ranked results with evidence.

### `build-inputs`
Builds the `/upload` payload from context + selected candidates.

### `aggregate-run-metrics`
Aggregates per-run metrics into a daily JSON summary (local-only).

## JSON schema

See `apps/agentic_gateway/models/schemas.py`.

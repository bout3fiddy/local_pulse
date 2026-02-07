# Agent Service

This folder is intentionally self-contained. It provides the **agentic input layer**
for Local Pulse: search-backed, extension-driven ingestion that feeds the **existing
static pipeline** unchanged.

## What this is for

- Extension-first ingestion: **poster image + Instagram metadata → draft ready for review**.
- Keep the static pipeline stable while automating user inputs (event URL, ticketing, entity sites).
- Generate run artifacts (queries, candidates, evidence) for debugging and tuning.

Primary entrypoint:
- **Agent API service** (`apps/agent/main.py`) with `/api/agentic/ingest`.

## Components

- **Agent API service** (`apps/agent/main.py`) for extension ingestion.
- **Runtime scaffold** (`apps/agent/runtime`) for pi-agent-core tools + event normalization (TypeScript → `dist/`).
- **Search utilities** (`apps/agent/search`) for Exa search + evidence.
- **Pipeline helpers** (`apps/agent/pipeline`) for input synthesis and scraping.
- **Legacy CLI** (`apps/agent/cli.py`) for helper utilities (deprecated; use `/api/agentic/ingest`).

## Layout

- `pipeline/` — core pipeline operations (input synthesis, scraping, context helpers).
- `storage/` — DB pools + entity storage helpers.
- `models/` — Pydantic schemas for agent payloads.
- `util/` — shared utilities (errors, JSON helpers).
- `docs/` — integration notes (if present).

## Prerequisites

- **Python 3.12 + uv** (repo uses `uv.lock`).
- **Ingestion API** reachable at `settings.ingestion_api_url`.
- **Supabase JWT** from the web app for authenticated uploads.
- **EXA_API_KEY** for search (required).
- **PI_PROVIDER=openai-codex** (default): `~/.codex/auth.json` (or `CODEX_AUTH_PATH`) with
  `tokens.access_token`.
- **PI_PROVIDER=openai**: **OPENAI_API_KEY** (or `OPENAI_API_KEY` in `~/.codex/auth.json`).
- **PI_PROVIDER=openrouter**: **OPENROUTER_LOCAL_AGENT_KEY** or **OPENROUTER_API_KEY**.

## Environment variables

Required:
- `EXA_API_KEY` — Exa Search + Contents (search input automation).

Provider-specific:
- `OPENAI_CODEX_ACCESS_TOKEN` (or `CODEX_ACCESS_TOKEN`) — optional override when
  `PI_PROVIDER=openai-codex`.
- `OPENROUTER_LOCAL_AGENT_KEY` or `OPENROUTER_API_KEY` — required when `PI_PROVIDER=openrouter`.
- `OPENAI_API_KEY` — required when `PI_PROVIDER=openai`.
- `CODEX_AUTH_PATH` — optional path to codex auth file or directory
  (defaults to `~/.codex`, uses `~/.codex/auth.json` if a directory).

Optional:
- `ALLOW_LOCAL_URLS=true` — allow localhost/LAN URL scraping in local mode.
- `PI_PROVIDER`, `PI_MODEL`, `PI_THINKING_LEVEL`, `PI_AGENT_BIN`, `PI_AGENT_SCRIPT`,
  `PI_AGENT_TIMEOUT_SECONDS` — override agent runtime defaults (defaults live in
  `apps/agent/settings.py`).
  Example: `PI_PROVIDER=openai-codex`, `PI_MODEL=gpt-5.3-codex`, `PI_THINKING_LEVEL=off`.

Non-secret defaults (region, result counts, livecrawl, etc.) live in
`apps/agent/settings.py` to avoid env fatigue.

## Runtime build

```bash
cd apps/agent/runtime
bun install
bun run build
```

## Setup

```bash
# Python deps
uv sync
```

## Quickstart (agentic API)

```bash
# Run the agent service
uv run uvicorn apps.agent.main:app --reload --port 8003
```

Then POST to `/api/agentic/ingest` with a Supabase JWT and a poster image.

Run event stream:
- SSE: `/api/agentic/runs/{run_id}/events`
- Websocket (optional): `/api/agentic/runs/{run_id}/events/ws` (requires `Authorization` header; query params are not supported)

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

### `assemble-ingestion-metadata`
Builds ingestion metadata from context + selected candidates (legacy `build-inputs` is deprecated).

### `aggregate-run-metrics`
Aggregates per-run metrics into a daily JSON summary (local-only).

## JSON schema

See `apps/agent/models/schemas.py`.

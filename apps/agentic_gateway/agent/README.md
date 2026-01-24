# Agentic runner (Gemini Interactions + gateway)

This is the **local** orchestrator that drives the admin-only ingestion workflow end-to-end.

It uses:
- **Gemini GenAI Interactions API** (`@google/genai`) for orchestration + tool calling.
- The deterministic Python gateway in `apps/agentic_gateway/cli.py` to write to the DB.

## One-time setup

```bash
cd apps/agentic_gateway/agent
bun install
```

## Required environment

- `ADMIN_EMAIL` (used for poster ownership)
- `GEMINI_API_KEY` (Gemini API key)

Optional:
- `GEMINI_MODEL` (default: `gemini-3-flash-preview`)
- `GEMINI_MAX_STEPS` / `AGENTIC_MAX_STEPS` (tool loop cap)
- `MAX_SCRAPE_URLS` (default: 8)
- `DEFAULT_REGION` (default: `unknown`)
- `VISION_MAX_TOKENS`, `COMPILER_MAX_TOKENS`

## Approval-gated flow (prepare + apply)

Prepare runs **without DB writes** and emits a quality report for approval:

```bash
cd apps/agentic_gateway/agent
bun run ingest:prepare -- \
  --image ../../../../incoming/poster.jpg \
  --admin-email you@example.com
```

This writes `.agentic_runs/<run_id>/agentic_packet.json` and `quality_report.json`.

Optional metadata (mirrors ingestion metadata):
- `--user-urls <file|csv>`
- `--location-hint "City, Country"`
- `--extra-context "freeform notes"`
- `--ticketing-url "https://tickets.example.com"`
- `--venue-place-id "<google_places_id>"`

Apply runs the DB insert + packet apply once approved:

```bash
cd apps/agentic_gateway/agent
bun run ingest:apply -- <run_id> --db local
```

DB selection:
- `--db local` → `DATABASE_URL`
- `--db prod` → `DATABASE_URL_PROD` or `PROD_DATABASE_URL`

## Direct apply flow (single command)

```bash
cd apps/agentic_gateway/agent
bun run ingest -- \
  --image ../../../../incoming/poster.jpg \
  --admin-email you@example.com
```

## Optional enrichment providers

If you want Spotify/SoundCloud enrichment during prepare, set:

- `SPOTIFY_CLIENT_ID` + `SPOTIFY_CLIENT_SECRET`
- `SOUNDCLOUD_CLIENT_ID` + `SOUNDCLOUD_CLIENT_SECRET`

Non-music providers (Instagram, EventPlatform, WebsiteMetadata, Wikipedia) are enabled automatically.

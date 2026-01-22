# Agentic runner (AI SDK + Claude Code)

This is the **local** orchestrator that drives the admin-only ingestion workflow end-to-end.

It uses:
- **AI SDK v6** (`ai`) for structured calls.
- **Claude Code Provider** (`ai-sdk-provider-claude-code`) so you can use your **Claude Pro/Max subscription** (no API keys).
- The deterministic Python gateway in `apps/agentic_gateway/cli.py` to write to the DB.

## One-time setup

```bash
cd apps/agentic_gateway/agent
bun install

# install claude CLI + login
npm install -g @anthropic-ai/claude-code
claude login
```

## Run

```bash
cd apps/agentic_gateway/agent
bun run ingest -- \
  --image ../../../../incoming/poster.jpg \
  --admin-email you@example.com
```

The runner:
1. `create-poster` (DB insert + storage)
2. Moondream extraction (`moondream-extract`)
3. URL discovery + scraping (`scrape-url`)
4. Vision normalization (Opus)
5. Venue resolve (Google Places if key present)
6. Entity enrichment (Tavily if key present)
7. Compilation (uses existing compiler prompt)
8. Validation + repair loop
9. `apply` to persist compiled pulse script + search_blob + entities + events

Outputs are persisted to a per-run folder under `.agentic_runs/<poster_id>/<run_id>/` at repo root.

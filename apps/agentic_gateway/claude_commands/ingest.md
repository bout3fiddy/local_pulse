# /ingest

Usage:

```
/ingest path/to/poster.jpg
```

This command runs the **admin-only local agentic ingestion** pipeline in **prepare mode** (no DB writes):

1) Codex vision extraction (poster image → structured JSON)
2) URL scraping
3) Codex research + compilation
4) Writes `agentic_packet.json` + `quality_report.json` under `.agentic_runs/<run_id>/`

## Preconditions

- You are in the repo root.
- You have logged into Codex CLI (`codex login`).
- Env vars exported:
  - `ADMIN_EMAIL` (your login email used for ownership)
  - `MODEL_SERVICE_URL` (embeddings)
  - optional: `TAVILY_API_KEY`, `GOOGLE_PLACES_API_KEY`
  - optional: `SPOTIFY_CLIENT_ID`, `SPOTIFY_CLIENT_SECRET`
  - optional: `SOUNDCLOUD_CLIENT_ID`, `SOUNDCLOUD_CLIENT_SECRET`
  - optional: `CODEX_MODEL`, `CODEX_REASONING_EFFORT` (default gpt-5.2 + low)

## Execute

Run:

```bash
cd apps/agentic_gateway/agent
bun install
bun run ingest:prepare -- "$1"
```

The script prints a JSON result with `run_id`, `recommendation`, and any missing fields.

Use `/approve <run_id> [local|prod]` to apply after review.

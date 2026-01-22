# /ingest

Usage:

```
/ingest path/to/poster.jpg
```

This command runs the **admin-only local agentic ingestion** pipeline:

1) Creates a poster row + stores the image (deterministic gateway)
2) Moondream Station OCR/extraction (local)
3) Claude (Opus) research + compilation
4) Writes `events`, `entities`, `vision_analysis`, and `compiled_pulse_script` into Postgres

## Preconditions

- You are in the repo root.
- You have logged into Claude Code (`claude login`).
- Moondream Station is running locally (default endpoint `http://localhost:2020/v1`).
- Env vars exported:
  - `ADMIN_EMAIL` (your login email used for `uploaded_by`)
  - `DATABASE_URL` (service/owner DB URL)
  - optional: `TAVILY_API_KEY`, `GOOGLE_PLACES_API_KEY`

## Execute

Run:

```bash
cd apps/agentic_gateway/agent
bun install
bun run ingest -- "$1"
```

The script prints a JSON result with `poster_id` and (if possible) a `localpulse.nl` link.

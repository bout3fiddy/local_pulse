# Agentic runner (Codex CLI + gateway)

This is the **local** orchestrator that drives the admin-only ingestion workflow end-to-end.

It uses:
- **Codex CLI** (OAuth via ChatGPT login) for vision + reasoning.
- The deterministic Python gateway in `apps/agentic_gateway/cli.py` to write to the DB.

## One-time setup

```bash
cd apps/agentic_gateway/agent
bun install

# install codex CLI + login
npm install -g @openai/codex
codex login
```

## Approval-gated flow (prepare + apply)

Prepare runs **without DB writes** and emits a quality report for approval:

```bash
cd apps/agentic_gateway/agent
bun run ingest:prepare -- \
  --image ../../../../incoming/poster.jpg \
  --admin-email you@example.com
```

This writes `.agentic_runs/<run_id>/agentic_packet.json` and `quality_report.json`.

Apply runs the DB insert + packet apply once approved:

```bash
cd apps/agentic_gateway/agent
bun run ingest:apply -- <run_id> --db local
```

DB selection:
- `--db local` → `DATABASE_URL`
- `--db prod` → `DATABASE_URL_PROD` or `PROD_DATABASE_URL`

## Model selection (Codex CLI)

Prepare defaults to **gpt-5.2** with **low** reasoning effort for speed.
Override with:

- `CODEX_MODEL` (e.g., `gpt-5.2`)
- `CODEX_REASONING_EFFORT` (e.g., `low`, `medium`, `high`)

## One-step watcher (Takopi auto-put)

If Takopi auto-saves images to `incoming/`, run a watcher to auto-prepare:

```bash
cd apps/agentic_gateway/agent
bun run watch:incoming -- --dir ../../../../incoming
```

## Optional enrichment providers

If you want Spotify/SoundCloud enrichment during prepare, set:

- `SPOTIFY_CLIENT_ID` + `SPOTIFY_CLIENT_SECRET`
- `SOUNDCLOUD_CLIENT_ID` + `SOUNDCLOUD_CLIENT_SECRET`

# Takopi integration (Telegram → Local Agentic Gateway)

Takopi bridges Telegram uploads to your local Codex CLI agent. This integration aims for a **one-step, approval-gated** flow:

1) You upload a poster image in Telegram.
2) Takopi auto-saves the file locally.
3) A watcher runs **prepare** (no DB writes) and posts a quality summary.
4) You approve with `/approve <run_id> [local|prod]`.
5) The pipeline writes to the chosen DB.

## 1) Preconditions

- Repo checked out on the Mac mini (or VM).
- Codex CLI installed and logged in (ChatGPT OAuth via `codex login`).
- This repo can reach your DB + storage (env vars).

## 2) Takopi: run locally

Follow Takopi's README to:
- create the Telegram bot
- run `takopi` on the Mac mini
- run Takopi as the transport layer (Codex runs separately)

## 3) File handling (auto-put)

Configure Takopi to save Telegram attachments into the repo, e.g.:

```
incoming/
```

Takopi should auto-save new files into this folder.

## 4) (Optional) Local slash commands

If you still want slash commands, you can keep using `.claude/commands/` as thin wrappers.

From the repo root:

```bash
mkdir -p .claude/commands
ln -sf apps/agentic_gateway/claude_commands/ingest.md .claude/commands/ingest.md
ln -sf apps/agentic_gateway/claude_commands/approve.md .claude/commands/approve.md
```

`/ingest` runs **prepare** manually (if you want to trigger by path).
`/approve` runs **apply** after you review the quality report.

## 5) Run the watcher (one-step)

```bash
cd apps/agentic_gateway/agent
bun install
bun run watch:incoming -- --dir ../../../../incoming
```

Now any new file saved to `incoming/` will run `ingest:prepare` automatically.

## 6) Environment

Export these in the terminal that runs Takopi (and the watcher):

- `ADMIN_EMAIL` (must match your LocalPulse account email)
- `DATABASE_URL` (local Postgres)
- `MODEL_SERVICE_URL` (embeddings)
- `STORAGE_BACKEND` + related vars (same as ingestion service)

Optional:
- `TAVILY_API_KEY` (better URL + social link discovery)
- `GOOGLE_PLACES_API_KEY` (better venue disambiguation)
- `SPOTIFY_CLIENT_ID` + `SPOTIFY_CLIENT_SECRET` (Spotify enrichment)
- `SOUNDCLOUD_CLIENT_ID` + `SOUNDCLOUD_CLIENT_SECRET` (SoundCloud enrichment)
- `CODEX_MODEL` (override default gpt-5.2)
- `CODEX_REASONING_EFFORT` (override default low)

## 7) Approve + apply

After prepare, Takopi posts a summary with the `run_id`. Approve with:

```
/approve <run_id> local
```

Or for prod:

```
/approve <run_id> prod
```

## 8) Confirm end-to-end

1) Send a poster image.
2) Wait for the quality report (prepared).
3) `/approve <run_id> local`.
4) Open the admin UI and verify you can edit it (`uploaded_by = ADMIN_EMAIL`).

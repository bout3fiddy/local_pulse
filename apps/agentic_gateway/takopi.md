# Takopi integration (Telegram → Claude Code → /ingest)

Takopi is a Telegram bridge that can run a local engine like **Claude Code** on your Mac mini.

Target UX:
1) You send a poster image to your Telegram bot.
2) You send `/claude /ingest <path-to-image>`.
3) The local runner ingests + enriches and writes to your DB, owned by `ADMIN_EMAIL`.

## 1) Preconditions

- Repo checked out on the Mac mini (or VM).
- Claude Code installed and logged in.
- Moondream Station running locally.
- This repo can reach your DB + storage (env vars).

## 2) Takopi: run locally

Follow Takopi's README to:
- create the Telegram bot
- run `takopi` on the Mac mini
- enable the **Claude Code** engine

## 3) File handling

Takopi can save attachments to disk. Configure it to store incoming files under e.g.
`/home/.../repo/incoming/`.

Then the message you send can reference the saved path, e.g.

```
/claude /ingest incoming/2026-01-20_19-03-12_poster.jpg
```

## 4) Make /ingest available

Claude Code looks for command definitions in `.claude/commands/`.

From the repo root:

```bash
mkdir -p .claude/commands
ln -sf apps/agentic_gateway/claude_commands/ingest.md .claude/commands/ingest.md
```

## 5) Environment

Export these in the terminal that runs Takopi:

- `ADMIN_EMAIL` (must match your LocalPulse account email)
- `DATABASE_URL` (service role or direct Postgres)
- `MODEL_SERVICE_URL` (for embeddings)
- `STORAGE_BACKEND` + related vars (same as ingestion service)

Optional:
- `TAVILY_API_KEY` (better URL + social link discovery)
- `GOOGLE_PLACES_API_KEY` (better venue disambiguation)

## 6) Confirm end-to-end

1) Send a poster image
2) Run `/claude /ingest <path>`
3) Wait for the final JSON with `poster_id`
4) Open your admin UI and verify you can edit it (ownership = `uploaded_by = ADMIN_EMAIL`).

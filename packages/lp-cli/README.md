# @localpulse/cli

CLI for [Local Pulse](https://localpulse.nl) — ingest event posters, search events, and manage credentials.

## Install

**Via bunx (zero-install):**

```sh
bunx @localpulse/cli --help
```

**Global install:**

```sh
bun add -g @localpulse/cli
localpulse --help
```

See the package on [npm](https://www.npmjs.com/package/@localpulse/cli).

## Quick start

```sh
# Authenticate
localpulse auth login --token lp_cli_...

# Search upcoming events
localpulse search "techno amsterdam"

# Search with filters
localpulse search "festival" --date weekend --tz Europe/Amsterdam

# Include past events
localpulse search "amsterdam" --all

# Structured JSON output
localpulse search "berlin" --json

# Publish an event in one shot (audit blocks on warnings)
localpulse publish event.json poster.jpg

# Create a draft without publishing (publish later from the web editor)
localpulse drafts create event.json poster.jpg

# Lint a draft JSON offline (schema + editorial audit, no network)
localpulse drafts lint event.json
```

## Commands

### `auth login`

Authenticate with a CLI token. Get one at [localpulse.nl/dev](https://localpulse.nl/dev).

### `auth logout`

Remove stored credentials.

### `publish <event.json> <poster.jpg> [extras…]`

Publish an event to Local Pulse from a structured JSON + poster (image or video). Runs schema validation, the editorial quality audit (audit warnings BLOCK publish — use `--force` to bypass), uploads media, creates + publishes the draft, and prints the live event URL. Pass `--dry-run` to validate without uploading.

### `drafts create <event.json> <poster.jpg> [extras…]`

Same upload pipeline as `publish`, but leaves the draft at `ready` status so you can review and publish it later from the web editor. Audit warnings are printed but do NOT block creation.

### `drafts lint <event.json>`

Offline schema + editorial audit — no network. Useful before running `publish`.

### `drafts list`, `drafts delete <id>`, `drafts guide`

Manage drafts and print the editorial charter.

### `search <query>`

Search upcoming events by default. Supports `--city`, `--date today|weekend|upcoming`, `--tz`, `--all` (include past), `--json`, `--limit`, `--cursor`.

All commands support `--json` for structured, machine-parseable output.

## Environment variables

| Variable | Purpose |
|----------|---------|
| `LP_TOKEN` | Override stored token |
| `LP_API_URL` | Override API URL (default: `https://localpulse.nl`) |

## License

MIT

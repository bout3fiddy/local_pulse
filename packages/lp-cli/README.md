# @localpulse/cli

CLI for [Local Pulse](https://localpulse.nl) — ingest event posters, search events, and manage credentials.

## Install

**Via bunx (zero-install):**

```sh
bunx @localpulse/cli --help
```

**Standalone binary:**

Download the latest binary for your platform from the [releases page](https://github.com/localpulse/local_pulse/releases), then:

```sh
chmod +x localpulse
./localpulse --help
```

## Quick start

```sh
# Authenticate
localpulse auth login --token lp_cli_...

# Search events
localpulse search "techno amsterdam" --date weekend --tz Europe/Amsterdam

# Ingest a poster (creates a draft for review)
localpulse ingest poster.jpg --research metadata.json

# Ingest directly (skip draft)
localpulse ingest poster.jpg --research metadata.json --force
```

## Commands

### `auth login`

Authenticate with a CLI token. Get one at [localpulse.nl/dev](https://localpulse.nl/dev).

### `auth logout`

Remove stored credentials.

### `ingest <file> --research <payload.json>`

Upload an event poster with research metadata. By default creates a draft for review at `localpulse.nl/publish/edit/<id>`. Use `--force` to submit directly. Use `--generate-skeleton` to see the research JSON format.

### `search <query>`

Search events by text. Supports `--city`, `--date today|weekend`, `--tz`, `--limit`, `--cursor`.

## Environment variables

| Variable | Purpose |
|----------|---------|
| `LP_TOKEN` | Override stored token |
| `LP_API_URL` | Override API URL (default: `https://localpulse.nl`) |

## License

MIT

# `localpulse` CLI

- **Source**: `packages/lp-cli/` (`@localpulse/cli`, TypeScript/Bun). Published to npm as `@localpulse/cli`.
- **Linked globally** via `bun install -g @localpulse/cli`; symlink at `~/.bun/bin/localpulse` points into the repo source — edits to `packages/lp-cli/src/` take effect immediately without re-linking.
- **Config file**: `~/.config/localpulse/config.json`.

## Targeting an API URL

| Priority | Method | Example |
|----------|--------|---------|
| 1 (highest) | Env var | `LP_API_URL=http://localhost:8000 localpulse search "test"` |
| 2 | Persistent config | `localpulse config set api-url http://localhost:8000` |
| 3 (default) | Production | `https://localpulse.nl` (restored by `localpulse config reset`) |

Check current target: `localpulse config` (or `localpulse config --json`).

## Commands quick-ref

| Command | Purpose | Key flags |
|---------|---------|-----------|
| `publish <event.json> <poster> [extra...]` | Publish event + media | `--dry-run`, `--force`, `--json` |
| `drafts list` | List submission drafts | `--status <uploading\|ready\|failed>`, `--json` |
| `drafts create <event.json> <poster> [extra...]` | Create draft without publishing | `--dry-run`, `--force`, `--json` |
| `search <query>` | Search upcoming events | `--city`, `--date`, `--all`, `--limit`, `--json` |
| `edit <poster_id>` | View/update published event (incl. entities) | `--set key=value` (repeatable), `--json` |
| `auth login --token <token>` | Authenticate | `auth status`, `auth logout` |
| `config` | Show/change config | `set api-url <url>`, `reset` |

All commands accept `--json` for structured output.

A quality audit runs before `publish` (blocks unless `--force`) and `drafts create` (warns only).

## Version & updates

- Check version: `localpulse --version`.
- The CLI runs directly from repo source via the Bun symlink. To get the latest version: `cd packages/lp-cli && git pull && bun install` (only needed if dependencies changed; code changes are picked up automatically).
- Build standalone binaries: `cd packages/lp-cli && bun run build` (current platform) or `bun run build:all` (darwin-arm64, darwin-x64, linux-x64) → outputs to `packages/lp-cli/dist/`.

## Auth

- Production requires a token: `localpulse auth login --token lp_cli_...`.
- Local dev (`localhost`) skips auth automatically.
- Env override: `LP_TOKEN=<token>` (takes precedence over stored credential).
- Check status: `localpulse auth status` (or `--json`).

## Testing the published CLI against production

The dev symlink (`~/.bun/bin/localpulse`) runs repo source directly. To test the npm-published version without conflicting with the dev setup:

```bash
# 1. Publish latest
cd packages/lp-cli && npm publish

# 2. Run the published version ephemerally (no install conflict)
LP_API_URL=https://localpulse.nl bunx @localpulse/cli@latest search "amsterdam"
LP_API_URL=https://localpulse.nl LP_TOKEN=lp_cli_... bunx @localpulse/cli@latest edit <poster_id> --set title="Test"
```

- `bunx` runs the npm version without touching the dev symlink.
- `LP_API_URL` overrides the persistent config (which may point at localhost) so you don't need to `config reset`.
- `LP_TOKEN` injects auth without storing credentials.

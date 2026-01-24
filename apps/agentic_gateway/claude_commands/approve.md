# /approve

Usage:

```
/approve <run_id> [local|prod]
```

This command applies a **prepared** agentic packet to the selected DB.

## Preconditions

- You are in the repo root.
- Env vars exported:
  - `ADMIN_EMAIL`
  - `DATABASE_URL` (for local)
  - `DATABASE_URL_PROD` or `PROD_DATABASE_URL` (for prod)

## Execute

Run:

```bash
cd apps/agentic_gateway/agent
bun install
bun run ingest:apply -- "$1" --db "${2:-local}"
```

The script prints a JSON result with `poster_id` and `status`.

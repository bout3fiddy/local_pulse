---
name: observability-cli
description: Use the repo-local `lp-obs` CLI first for Local Pulse observability. Broad asks must start with `lp-obs report infra`.
---

# Observability CLI

Use this skill for Local Pulse production observability asks.

## Trigger

- broad asks such as "how is prod?", "full infra report", "observability update", "what changed?", or "latest production update"
- explicit `lp-obs` requests
- provider-focused observability asks that map to Railway, Cloudflare, Sentry, or Postgres

## Default execution order

1. Open [index.md](../../observability/index.md) for routing and policy only.
2. For broad asks, the first operational action is:

   ```bash
   ./bin/lp-obs report infra --profile production --last <complete-window> --compare previous --format json
   ```

3. If the shell entrypoint is unavailable, use the repo script instead:

   ```bash
   bun run lp-obs -- report infra --profile production --last <complete-window> --compare previous --format json
   ```

4. For focused follow-up, stay inside the CLI before touching raw provider surfaces:
   - `./bin/lp-obs railway health --profile production --format json`
   - `./bin/lp-obs railway deploys --profile production --format json`
   - `./bin/lp-obs railway logs --profile production --last <window> --format json`
   - `./bin/lp-obs cloudflare traffic --profile production --last <window> --format json`
   - `./bin/lp-obs cloudflare edge-errors --profile production --last <window> --format json`
   - `./bin/lp-obs sentry counts --profile production --last <window> --format json`
   - `./bin/lp-obs sentry issues --profile production --last <window> --format json`
   - `./bin/lp-obs sentry tags --profile production --format json`
   - `./bin/lp-obs sentry releases --profile production --format json`
   - `./bin/lp-obs postgres validate --profile production --format json`
   - `./bin/lp-obs postgres freshness --profile production --format json`
   - `./bin/lp-obs postgres events --profile production --format json`
5. Open the matching provider runbook only if the CLI marks a section unavailable, sampled, contradictory, or explicitly requires raw fallback.
6. Open [installation.md](../../observability/installation.md) only when the CLI itself is missing or its contract/auth checks fail.

## Guardrails

- Do not start with a hand-built Railway plus Cloudflare plus Sentry plus Postgres sweep.
- Do not answer from memory.
- Use an explicit complete comparison window.
- Treat the `report infra` preflight as the auth and capability summary unless the CLI itself is failing.
- For Postgres, do not trust an ambient `DATABASE_URL` until the target is validated against `public.posters`, `public.events`, and `public.entities`.
- Distinguish traffic from users, inventory from popularity, and live incidents from stale or unavailable sections.

## Raw fallback map

- Cloudflare raw GraphQL or dashboard checks: [cloudflare.md](../../observability/cloudflare.md)
- Railway status, deploy, log, or DB bridge commands: [railway.md](../../observability/railway.md)
- Sentry MCP or `sentry-cli` specialist flows: [sentry.md](../../observability/sentry.md)
- Postgres validation or SQL drill-down: [postgres.md](../../observability/postgres.md)

## Answer contract

Every observability answer should still state:

1. the exact window
2. the primary source
3. the freshness or validation note
4. the key result
5. the caveat or unavailable section

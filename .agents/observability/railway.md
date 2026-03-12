---
owner: platform
last_verified: 2026-03-12
---

# Railway Observability

Use this guide only after `lp-obs report infra` or `lp-obs railway ...` marks the Railway section degraded, unavailable, or in need of raw deploy or log detail.

## CLI-first path

- Broad production asks start with `lp-obs report infra`.
- Focused follow-up stays inside the CLI first:

  ```bash
  ./bin/lp-obs railway health --profile production --format json
  ./bin/lp-obs railway deploys --profile production --format json
  ./bin/lp-obs railway logs --profile production --last <window> --format json
  ```

Use raw Railway commands only if those commands still leave the question unresolved.

Railway is authoritative for service health, deployment correlation, runtime logs, and the database bridge into Postgres. It is not the primary source for browser performance, deep issue RCA, or product analytics.

## Raw fallback preflight

```bash
railway --version
railway whoami --json
railway status --json
```

If the repo is not linked to the right project or environment, fix that before reading logs or deployments.

## Canonical service model

Local Pulse production services:

- `frontend`
- `enrichment-worker`
- `queue-worker`

The repo-specific deploy/runbook lives in [platform/infra/AGENTS.md](../../platform/infra/AGENTS.md).

## Raw fallback triage

### Service health

```bash
railway service status --all --json | jq
```

### Deployment history

```bash
railway deployment list --service frontend --environment production --limit 10 --json | jq
railway deployment list --service enrichment-worker --environment production --limit 10 --json | jq
railway deployment list --service queue-worker --environment production --limit 10 --json | jq
```

### Runtime logs

```bash
railway logs --service frontend --environment production --lines 200 --json | jq
railway logs --service enrichment-worker --environment production --lines 200 --json | jq
railway logs --service queue-worker --environment production --lines 200 --json | jq
```

Recommended log workflow:

1. Pick the explicit incident window.
2. Start with the most likely affected service.
3. Confirm whether the same error appears across multiple services.
4. If the logs show application errors, jump to Sentry.
5. If the logs show connection or startup issues, correlate with deploys and database availability.

## Database bridge

Railway is the safest operational bridge when you do not already have a direct `DATABASE_URL` in scope, or when the direct URL looks suspicious.

```bash
railway connect postgres
```

If the database service name is not `postgres`, inspect the linked services first:

```bash
railway status --json | jq
```

Warnings:

- For production observability, do not assume an ambient `DATABASE_URL` is the correct target just because it connects.
- Runtime `DATABASE_URL` values that point at `*.railway.internal` may work inside Railway networking but fail from the local shell.

Current production may expose a non-generic DB service name such as `Postgres-DMF1`, so prefer the actual service name from `railway status --json` when connecting:

```bash
railway connect Postgres-DMF1 --environment production
```

After connecting, validate the target before running observability queries:

```sql
select
  to_regclass('public.posters') as posters_table,
  to_regclass('public.events') as events_table,
  to_regclass('public.entities') as entities_table;
```

Prefer direct `psql "${DATABASE_URL}"` only after you have verified that the URL lands on the same app database.

## Log classification caveat

Repeated frontend `POST /mcp` `404 Not Found` lines can be client misuse or probing noise rather than a frontend outage.

Treat them as actionable only if they correlate with:

- user-facing failures on the same path or host
- a drop in the expected `200` or `202` MCP responses
- a deployment change that altered MCP routing behavior

Otherwise note them as noisy logs and continue with the broader sweep.

## Metrics and usage caveat

- Railway CLI is strong for status, deployments, and logs.
- If the question is about CPU, memory, or spend and the CLI does not expose it cleanly, say that the answer is dashboard or API first. Do not fall back to retired Postgres cost rollups.

## Fallback order

1. `./bin/lp-obs railway ...`
2. Raw Railway CLI for service status, deploys, logs, and DB bridge.
3. Sentry for application-error drill-down.
4. Postgres for data freshness or product-side symptoms.
5. Cloudflare for request-volume context.

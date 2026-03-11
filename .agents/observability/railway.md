---
owner: platform
last_verified: 2026-03-11
---

# Railway Observability

Use Railway for service health, deployment correlation, runtime logs, and the database bridge into Postgres.

## Use and do not use

Use Railway when the question is:

- which service is unhealthy?
- what changed recently?
- what do runtime logs say?
- did a deployment correlate with the issue?
- how do I connect to the production database?

Do not use Railway as the primary source for:

- detailed product analytics
- browser performance
- deep issue diagnosis when Sentry MCP can answer it better

## Preflight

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

The repo-specific deploy/runbook lives in [platform/infra/AGENTS.md](/Users/swadhinnanda/Projects/git/local_pulse_observability/platform/infra/AGENTS.md).

## Service health

```bash
railway service status --all --json | jq
```

Use this first for:

- which service is failing
- whether the failure is deploy-time or runtime
- whether multiple services degraded at once

## Deployment history

```bash
railway deployment list --service frontend --environment production --limit 10 --json | jq
railway deployment list --service enrichment-worker --environment production --limit 10 --json | jq
railway deployment list --service queue-worker --environment production --limit 10 --json | jq
```

Use this when the question is:

- did a deploy happen in the incident window?
- which service changed first?
- is this issue isolated to one service image?

## Runtime logs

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

## Deployment correlation workflow

Use the same time window across Railway and Sentry.

```bash
railway service status --all --json | jq
railway deployment list --service frontend --environment production --limit 10 --json | jq
railway logs --service frontend --environment production --lines 200 --json | jq
```

Then compare with:

- Sentry release list and issue/regression timing
- Cloudflare traffic change in the same window
- Postgres freshness if the symptom is analytics-facing

## Database bridge

Railway is the safest operational bridge when you do not already have a direct `DATABASE_URL` in scope.

```bash
railway connect postgres
```

If the database service name is not `postgres`, inspect the linked services first:

```bash
railway status --json | jq
```

Prefer direct `psql "${DATABASE_URL}"` once you have a verified read-only connection string.

## Metrics and usage caveat

- Railway CLI is strong for status, deployments, and logs.
- Metrics and spend are not as CLI-first as the other workflows.
- If the question is about CPU, memory, or spend and the CLI does not expose it cleanly, document that the answer is dashboard/API-first and cross-check with Postgres `finance_*` or application signals.

## Fallback order

1. Railway CLI for service status, deploys, and logs.
2. Sentry for application errors and traces.
3. Postgres for data freshness or product-side symptoms.
4. Cloudflare for request-volume context.

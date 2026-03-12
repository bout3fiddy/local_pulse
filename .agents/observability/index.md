---
owner: platform
last_verified: 2026-03-12
---

# Observability Router

Use this guide when the user asks questions about production traffic, performance, errors, deployments, service health, event inventory, or cost.

## Consolidated update workflow

When the user asks for a broad update such as:

- "give me an observability update"
- "give me a full report on our infra"
- "give me a production report"
- "how is prod?"
- "give me the latest update"
- "how are things looking?"
- "what changed in production?"

route to [update.md](update.md).

That runbook defines the required sweep across Railway, Sentry, Cloudflare, and Postgres.

## First-pass routing

| Question | Primary surface | Secondary surface | Why |
| --- | --- | --- | --- |
| Are services healthy? | Railway CLI plus public health endpoints | Sentry, Railway logs | Railway is authoritative for deploy and runtime state. |
| Is traffic up? | Cloudflare GraphQL Analytics API | Cloudflare Web Analytics | Edge request volume belongs to Cloudflare first. |
| Which countries, paths, or referrers changed? | Cloudflare GraphQL Analytics API | Cloudflare Web Analytics | Cloudflare owns edge request geography and path mix. |
| Is the site slower? | Cloudflare Web Analytics and Observatory | Railway logs/health, Sentry traces | Start with browser and edge signals before blaming the backend. |
| What errors spiked? | Sentry MCP tools | Postgres `ops_sentry_*` rollups | MCP is fresher and richer than cached rollups. |
| Did a deploy cause this? | Railway deployments plus logs, then Sentry releases | Cloudflare traffic trend | Correlate every source over the same time window. |
| Which service is unhealthy? | Railway CLI | Sentry issues, Railway dashboard metrics | Railway is authoritative for deploy/runtime health. |
| Are events still present and upcoming? | Postgres `events` | Cloudflare top paths | Event inventory is relational data, not traffic. |
| Is spend rising? | Postgres `finance_*` rollups | Railway dashboard usage, OpenRouter activity | Keep infra spend and model spend separate. |

## Required preflight

1. Read [installation.md](installation.md).
2. Pick an explicit window before querying anything.
3. Verify auth for the chosen surface.
4. For Postgres, start from the Railway production database context, not from an ambient local `DATABASE_URL`.
5. Validate that the connection target actually exposes Local Pulse core app tables such as `public.posters`, `public.events`, and `public.entities`.
6. Check freshness before treating cached tables or rollups as truth.

## Preferred surfaces

- Start with machine-readable outputs: MCP tools, `--json`, GraphQL, and SQL.
- Treat dashboards as fallback inspection surfaces unless the product is dashboard-only.
- For Sentry diagnosis, prefer MCP over CLI.
- For Railway service health and deploy history, prefer Railway CLI over dashboard clicks.
- For Cloudflare traffic, prefer GraphQL over `wrangler`.

## Shared time-window rule

- Use complete windows, not partial windows.
- Preferred examples:
  - `last 24 complete hours vs previous 24 complete hours`
  - `last 7 complete UTC days vs previous 7 complete UTC days`
  - `last 4 complete ISO weeks vs previous 4 complete ISO weeks`
- When a source is local-time-oriented, name the timezone explicitly.
- Never compare a partial current day to a full prior day without saying so.

## Freshness contract

- Postgres event inventory is live relational data once the target is validated.
- Postgres cost and reliability rollups: check `max(day)` before treating them as current.
- Sentry: MCP results are usually fresher than Postgres rollups.
- Railway: logs and deployment history are near-real-time.
- Cloudflare: GraphQL traffic is the structured source; Web Analytics and Observatory may lag or be sampled differently.

## Reporting contract

Every observability answer should include:

1. The exact time window.
2. The primary source used.
3. A freshness statement.
4. The key metric definition.
5. The comparison result.
6. Caveats or fallbacks used.

Minimal answer shape:

```text
Window: 2026-03-01T00:00:00Z to 2026-03-08T00:00:00Z
Primary source: Postgres events
Freshness: target validated against posters/events/entities; max(event_datetime)=2026-04-02T19:00:00Z
Metric: upcoming_events = events where event_datetime >= now()
Result: 14 upcoming events across 41 posters
Caveats: this is inventory, not page popularity or active-user behavior
```

## Scope note

Self-rolled telemetry and GA-derived acquisition metrics are retired. Do not promise active users, search quality, acquisition, or page popularity unless a new trusted source has been introduced and documented.

## Next guide to open

- Install/auth/env setup: [installation.md](installation.md)
- Consolidated update workflow: [update.md](update.md)
- Cloudflare traffic and performance: [cloudflare.md](cloudflare.md)
- Railway service health and deploys: [railway.md](railway.md)
- Sentry issues, events, traces, releases: [sentry.md](sentry.md)
- Postgres event inventory, reliability, and cost queries: [postgres.md](postgres.md)

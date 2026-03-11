---
owner: platform
last_verified: 2026-03-11
---

# Observability Router

Use this guide when the user asks questions about traffic, product usage, performance, errors, deployments, service health, or cost.

## First-pass routing

| Question | Primary surface | Secondary surface | Why |
| --- | --- | --- | --- |
| Are real users up? | Postgres rollups in `telemetry_rollup_daily` and `ga_daily_acquisition` | Raw `search_telemetry`, Cloudflare Web Analytics | Product users and traffic are not the same thing. |
| Is traffic up? | Cloudflare GraphQL Analytics API | Cloudflare Web Analytics, GA4 rollups | Edge request volume belongs to Cloudflare first. |
| Which countries, channels, devices, or pages changed? | Postgres `ga_daily_*` or Cloudflare GraphQL, depending on the metric | Cloudflare Web Analytics | Choose GA/Postgres for users and sessions, Cloudflare for requests. |
| Is the site slower? | Cloudflare Web Analytics and Observatory | Railway logs/health, Sentry traces | Start with browser and edge signals before blaming the backend. |
| What errors spiked? | Sentry MCP tools | Postgres `ops_sentry_*` rollups | MCP is fresher and richer than cached rollups. |
| Did a deploy cause this? | Railway deployments plus logs, then Sentry releases | Cloudflare traffic trend | Correlate every source over the same time window. |
| Which service is unhealthy? | Railway CLI | Sentry issues, Railway dashboard metrics | Railway is authoritative for deploy/runtime health. |
| Did search quality get worse? | Postgres `telemetry_rollup_daily` and `search_telemetry` | Cloudflare traffic | Zero-result rate is a product metric, not a traffic metric. |
| Is spend rising? | Postgres `finance_*` rollups | Railway dashboard usage, OpenRouter activity | Keep infra spend and model spend separate. |

## Required preflight

1. Read [installation.md](/Users/swadhinnanda/Projects/git/local_pulse_observability/.agents/observability/installation.md).
2. Pick an explicit window before querying anything.
3. Verify auth for the chosen surface.
4. Check freshness before treating cached tables or rollups as truth.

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

- Postgres rollups: check `max(day)` and `telemetry_sync_state.last_success_at`.
- Sentry: MCP results are usually fresher than Postgres rollups.
- Railway: logs and deployment history are near-real-time; usage and metrics can be dashboard/API-first.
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
Primary source: Postgres telemetry_rollup_daily
Freshness: max(day)=2026-03-07, telemetry_sync_state.last_success_at=2026-03-08T00:12:00Z
Metric: active_users = distinct anon users per UTC day
Result: active users down 12.4% vs previous 7 complete UTC days
Caveats: rollups are external-sync tables; raw search_telemetry used to confirm zero-result rate
```

## Next guide to open

- Install/auth/env setup: [installation.md](/Users/swadhinnanda/Projects/git/local_pulse_observability/.agents/observability/installation.md)
- Cloudflare traffic and performance: [cloudflare.md](/Users/swadhinnanda/Projects/git/local_pulse_observability/.agents/observability/cloudflare.md)
- Railway service health and deploys: [railway.md](/Users/swadhinnanda/Projects/git/local_pulse_observability/.agents/observability/railway.md)
- Sentry issues, events, traces, releases: [sentry.md](/Users/swadhinnanda/Projects/git/local_pulse_observability/.agents/observability/sentry.md)
- Postgres product, acquisition, reliability, and cost queries: [postgres.md](/Users/swadhinnanda/Projects/git/local_pulse_observability/.agents/observability/postgres.md)

---
owner: platform
last_verified: 2026-03-12
---

# Observability Router

Use this guide when the user asks questions about production traffic, performance, errors, deployments, service health, or event inventory.

## Default execution surface

Load [../skills/observability-cli/SKILL.md](../skills/observability-cli/SKILL.md) and use the repo-local CLI first.

For broad asks, the first operational action is:

```bash
./bin/lp-obs report infra --profile production --last <complete-window> --compare previous --format json
```

If the shell entrypoint is unavailable, use the repo script:

```bash
bun run lp-obs -- report infra --profile production --last <complete-window> --compare previous --format json
```

Do not start with a manual Railway plus Cloudflare plus Sentry plus Postgres sweep unless the CLI has already marked a section unavailable or contradictory.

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

That runbook is CLI-first. The fallback layer is now consolidated in [provider-fallbacks.md](provider-fallbacks.md), not split across per-provider runbooks.

## First-pass routing

| Question | First action | Raw fallback |
| --- | --- | --- |
| Broad production update | `./bin/lp-obs report infra` | [update.md](update.md) plus [provider-fallbacks.md](provider-fallbacks.md) only for flagged sections |
| Service health, deploys, logs | `./bin/lp-obs railway ...` | [provider-fallbacks.md#railway](provider-fallbacks.md#railway) |
| Traffic or edge errors | `./bin/lp-obs cloudflare ...` | [provider-fallbacks.md#cloudflare](provider-fallbacks.md#cloudflare) |
| Issues, tags, releases | `./bin/lp-obs sentry ...` | [provider-fallbacks.md#sentry](provider-fallbacks.md#sentry) |
| Event inventory or freshness | `./bin/lp-obs postgres ...` | [provider-fallbacks.md#postgres](provider-fallbacks.md#postgres) |

## Required preflight

1. Pick an explicit complete comparison window before running anything.
2. Let `./bin/lp-obs report infra` or the targeted `./bin/lp-obs <provider>` command perform the first contract and capability pass.
3. Open [installation.md](installation.md) only if the CLI is missing or reports missing auth or env.
4. For Postgres, still fail closed unless the target exposes `public.posters`, `public.events`, and `public.entities`.

## Preferred surfaces

- Start with `./bin/lp-obs report infra` for broad asks.
- Stay inside `./bin/lp-obs railway`, `./bin/lp-obs cloudflare`, `./bin/lp-obs sentry`, and `./bin/lp-obs postgres` for focused follow-up.
- Treat [provider-fallbacks.md](provider-fallbacks.md) as the fallback-only execution guide.
- Treat dashboards as last-resort inspection surfaces unless the product area is dashboard-only.

## Shared time-window rule

- Use complete windows, not partial windows.
- Preferred examples:
  - `last 24 complete hours vs previous 24 complete hours`
  - `last 7 complete UTC days vs previous 7 complete UTC days`
  - `last 4 complete ISO weeks vs previous 4 complete ISO weeks`
- When a source is local-time-oriented, name the timezone explicitly.
- Never compare a partial current day to a full prior day without saying so.

## Freshness contract

- `./bin/lp-obs report infra` should be the first place you read freshness and availability.
- Postgres event inventory is live relational data once the target is validated.
- Railway logs and deployment history are near-real-time.
- Cloudflare GraphQL is the structured traffic source; browser-facing dashboards can lag or be sampled differently.
- Sentry issue and release sections still need explicit freshness notes, especially when the CLI has fallen back to raw provider checks.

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
- Repo-local CLI skill: [../skills/observability-cli/SKILL.md](../skills/observability-cli/SKILL.md)
- Consolidated update workflow: [update.md](update.md)
- Consolidated raw fallback guide: [provider-fallbacks.md](provider-fallbacks.md)

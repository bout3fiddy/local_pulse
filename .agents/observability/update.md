---
owner: platform
last_verified: 2026-03-12
---

# Consolidated Observability Update

Use this workflow when the user asks for a general update, status sweep, observability summary, health summary, daily update, latest update, or a broad "how are things looking?" report.

## First action

Run the repo-local report first:

```bash
./bin/lp-obs report infra --profile production --last <complete-window> --compare previous --format json
```

If the shell entrypoint is unavailable, use:

```bash
bun run lp-obs -- report infra --profile production --last <complete-window> --compare previous --format json
```

Do not start with a hand-built provider sweep. The report is now the default orchestration surface.

## Required behavior

Use `report infra` output as the backbone for the answer. Do not answer from memory. Prefer structured sources and explicit freshness statements.

Start with live CLI output before reading repo files or historical docs. Use repo context only after live surfaces have established current production state or when you need to explain confirmed drift.

## Execution order

1. Pick an explicit complete comparison window.
2. Run `./bin/lp-obs report infra`.
3. Treat the report preflight as the auth and capability summary.
4. If a section needs deeper inspection, stay inside the CLI first with `./bin/lp-obs railway ...`, `./bin/lp-obs cloudflare ...`, `./bin/lp-obs sentry ...`, or `./bin/lp-obs postgres ...`.
5. Open [provider-fallbacks.md](provider-fallbacks.md) only if the CLI marks a section unavailable, sampled, contradictory, or still too coarse for the question.
6. If a source is stale or missing, mark that section unavailable and continue with the other surfaces.
7. Use repo context only after live output is in hand.

Before the report body, emit a short preflight summary from the CLI output that states:

- which providers are authenticated
- whether Cloudflare analytics is actually readable for the configured zone
- whether the Postgres target is valid
- which sections are available versus unavailable for the chosen window

## Drill-down map

| If the report shows | Next action | Raw fallback |
| --- | --- | --- |
| degraded service health or deploy correlation need | `./bin/lp-obs railway health`, `deploys`, `logs` | [provider-fallbacks.md#railway](provider-fallbacks.md#railway) |
| traffic drop, edge 5xx, or Cloudflare unavailable | `./bin/lp-obs cloudflare traffic`, `edge-errors` | [provider-fallbacks.md#cloudflare](provider-fallbacks.md#cloudflare) |
| Sentry spike, unresolved issues, or release question | `./bin/lp-obs sentry counts`, `issues`, `tags`, `releases` | [provider-fallbacks.md#sentry](provider-fallbacks.md#sentry) |
| invalid DB target, stale freshness, or inventory question | `./bin/lp-obs postgres validate`, `freshness`, `events` | [provider-fallbacks.md#postgres](provider-fallbacks.md#postgres) |
| missing CLI or auth/env contract failure | `./bin/lp-obs doctor contract` | [installation.md](installation.md) |

## Minimum coverage

Every update should try to cover the following, but only when the primary source for that section is fresh enough to support the requested window:

- current service health
- recent deployments or config changes that might matter
- current error or issue spikes
- traffic trend
- browser/performance trend
- current event inventory

If a source is unavailable, stale, or missing auth, say so explicitly and continue with the other surfaces.

Do not turn stale or null data into an implied zero.

Self-rolled telemetry and GA-derived acquisition metrics are retired. Do not promise active users, searches, zero-result rate, acquisition, geo/device mix, or event-page popularity unless a new trusted source has been introduced and documented.

## Output shape

Use this section order:

1. Executive summary
2. Service and deploy health
3. Errors and reliability
4. Traffic and performance
5. Product and content state
6. Freshness and caveats

Within those sections, keep three distinctions explicit:

- live operational truth
- stale or unavailable data
- repo or config drift that explains operator friction but is not itself an incident

## Required details

For each section, state:

- name the exact time window
- name the primary source
- name the freshness check
- distinguish traffic from users
- distinguish event inventory counts from page popularity
- if a query returns zero rows or nulls, say whether the source itself is stale before interpreting that result

## Event/content rules

- Use the `events` table for event inventory counts.
- Do not infer page popularity from retired telemetry tables.
- If no trusted page-level source exists, say that popularity is currently unavailable.

## Fallback behavior

- If `events` is live, still report event inventory from `events` even when other sections are unavailable.
- If there is no trusted product-metrics source, mark user, search, acquisition, and popularity sections unavailable rather than inventing proxies.
- If the CLI reports an unavailable section, open only the matching provider doc instead of restarting a full manual sweep.

## Suggested phrasing

Keep the answer compact and decision-oriented. Lead with what changed, what is broken, and what needs attention now.

---
owner: platform
last_verified: 2026-03-11
---

# Consolidated Observability Update

Use this workflow when the user asks for a general update, status sweep, observability summary, health summary, daily update, latest update, or a broad "how are things looking?" report.

## Required behavior

Use the observability runbooks in this folder to gather the latest useful signal across Cloudflare, Railway, Sentry, and Postgres. Do not answer from memory. Prefer structured sources and explicit freshness statements.

Start with live provider checks before reading repo files or historical docs. Use repo context only after the live surfaces have established the current production state or when you need to explain confirmed drift.

## Required preflight checks

1. Pick an explicit complete comparison window.
2. Check Railway status and the public health endpoints first.
3. Verify auth for each surface you intend to use.
4. Run the minimal Cloudflare capability check before attempting the traffic section.
5. For Postgres, start from the Railway production DB context rather than a shell-level `DATABASE_URL` when possible.
6. Validate that the connection target exposes Local Pulse app tables such as `public.events`, `public.search_telemetry`, and `public.telemetry_rollup_daily`.
7. Run the Postgres freshness audit before promising KPI, acquisition, reliability-rollup, or spend sections.
8. If a source is stale or missing, mark that section unavailable and continue with the other surfaces.

Before the report body, emit a short preflight summary that states:

- which providers are authenticated
- whether Cloudflare analytics is actually readable for the configured zone
- whether the Postgres target is valid
- which sections are available versus unavailable for the chosen window

## Sources to cover

1. [railway.md](railway.md) for service health, deploy correlation, and runtime logs.
2. [sentry.md](sentry.md) for issue spikes, traces, releases, and active reliability problems.
3. [cloudflare.md](cloudflare.md) for traffic and browser-facing performance.
4. [postgres.md](postgres.md) for user metrics, auths, searches, views, content trends, event counts, acquisition, geo/device, and cost trends.

## Minimum coverage

Every update should try to cover the following, but only when the primary source for that section is fresh enough to support the requested window:

- current service health
- recent deployments or config changes that might matter
- current error or issue spikes
- traffic trend
- browser/performance trend
- active users and new users where available
- searches, zero-result rate, views/pageviews proxy, and auth completions
- current event inventory
- most visited event or poster pages
- acquisition/channel changes
- geo or device mix changes
- notable spend or model-usage changes

If a source is unavailable, stale, or missing auth, say so explicitly and continue with the other surfaces.
Do not turn stale or null data into an implied zero.

## Output shape

Use this section order:

1. Executive summary
2. Service and deploy health
3. Errors and reliability
4. Traffic and performance
5. User and product metrics
6. Content and events
7. Spend and cost
8. Freshness and caveats

Within those sections, keep three distinctions explicit:

- live operational truth
- stale or unavailable data
- repo or config drift that explains operator friction but is not itself an incident

## Required details

For each section:

- name the exact time window
- name the primary source
- name the freshness check
- distinguish traffic from users
- distinguish pageview/request metrics from product event metrics
- distinguish event inventory counts from event page popularity
- if a query returns zero rows or nulls, say whether the source itself is stale before interpreting that result

## Event/content rules

- Use the `events` table for event inventory counts.
- Use `telemetry_rollup_top_posters_weekly` as the current proxy for top visited event or poster pages unless a better event-level pageview source is available.
- If you cannot produce event-level popularity directly, say that the current page popularity signal is at poster/page level.

## Fallback behavior

- If Postgres rollups are stale but `events` is live, still report event inventory from `events`.
- If raw `search_telemetry` also trails the requested window, mark user and search metrics unavailable rather than reporting zeros.
- If `ga_daily_*` rollups are stale or null, skip acquisition and geo/device sections rather than substituting Cloudflare request data as user truth.
- If Sentry MCP queries are slow, split them into smaller count or issue-list queries and continue the rest of the update in parallel.

## Suggested phrasing

Keep the answer compact and decision-oriented. Lead with what changed, what is broken, and what needs attention now.

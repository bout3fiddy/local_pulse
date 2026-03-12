---
owner: platform
last_verified: 2026-03-12
---

# Postgres Observability

Use Railway Postgres as the canonical normalized query plane for event inventory, reliability rollups, cost trends, and schema validation.

## Preflight

For production observability, begin from the Railway production DB context. Do not start from a shell-level `DATABASE_URL` unless it has already been validated against that prod target.

```bash
test -n "${DATABASE_URL}"
psql "${DATABASE_URL}" -X -v ON_ERROR_STOP=1 -c 'select now();'
```

Prefer read-only credentials. Use `-X` on every call to avoid user-local `psqlrc` side effects.

`DATABASE_URL` must point at the Local Pulse production app database. A URL that merely connects is not enough; it must also expose the Local Pulse app tables used by this workflow.

Preferred prod-first workflow:

```bash
railway status --json | jq
railway connect Postgres-DMF1 --environment production
```

Use the actual production DB service name from Railway if it differs from `Postgres-DMF1`.

## Target validation

Before running observability queries, prove that you are on the correct database:

```bash
psql "${DATABASE_URL}" -X -v ON_ERROR_STOP=1 -c "
select current_database(), current_user, current_schema();
select
  to_regclass('public.posters') as posters_table,
  to_regclass('public.events') as events_table,
  to_regclass('public.entities') as entities_table;
"
```

Interpretation:

- if any of the `to_regclass(...)` checks are `null`, stop and fix the connection target before trusting any query
- if the Local Pulse core tables are missing, you are on the wrong database
- if the connection target came from an ambient local `DATABASE_URL`, treat that as suspect until it passes the validation above
- if the URL points at `*.railway.internal` and fails from the local shell, use Railway's DB bridge from [railway.md](railway.md)

## Source-of-truth map

| Metric family | Primary table | Class | Freshness check | Caveat |
| --- | --- | --- | --- | --- |
| Event inventory | `events` | live relational | `max(event_datetime)` | inventory count, not popularity |
| Reliability trend | `ops_sentry_project_stats_daily` | external-sync rollup | `max(day)` | not as fresh as Sentry MCP |
| Top Sentry issues | `ops_sentry_top_issues_daily` | external-sync rollup | `max(day)` | cached summary only |
| Unified cost trend | `finance_costs_daily` | external-sync rollup | `max(day)` | daily granularity |
| Model usage trend | `finance_openrouter_usage_daily` | external-sync rollup | `max(day)` | daily granularity |
| Auth user creation proxy | `auth.users` | live relational | `max(created_at)` | new-user creation only, not active-user truth |
| Per-poster API cost summary | `poster_costs` | live aggregate | `max(last_updated)` | summary table, not per-call detail |
| Per-call API cost detail | `api_call_metrics` | live detailed | `max(created_at)` if table is exposed | some prod roles may not expose this table |

## Shared freshness audit

Run this before trusting any rollup table:

```bash
psql "${DATABASE_URL}" -X -v ON_ERROR_STOP=1 -c "
select
  (select max(day) from ops_sentry_project_stats_daily) as sentry_day,
  (select max(day) from finance_costs_daily) as finance_day,
  (select max(day) from finance_openrouter_usage_daily) as openrouter_day,
  (select max(last_updated) from poster_costs) as poster_costs_last_updated,
  (select max(created_at) from api_call_metrics) as api_call_metrics_last_seen,
  (select max(event_datetime) from events) as max_event_datetime;
"
```

Interpretation:

- if `max(day)` trails the requested window, say so explicitly
- if `poster_costs_last_updated` or `api_call_metrics_last_seen` are null, poster-level cost detail may be unavailable
- `events` remains usable for inventory even when the rollup tables are stale

## Rules

- Use `events` for inventory and upcoming supply questions.
- Use `ops_sentry_*` only for historical summaries, not live incident response.
- Use `finance_*` for cost trend reporting, not for exact invoice reconciliation.
- Active users, search quality, acquisition, geo/device mix, and page-popularity metrics are intentionally unsupported after telemetry retirement unless a new documented source exists.
- If a query returns zero rows or all-null aggregates for the requested window, check `max(day)` or `max(created_at)` before reporting it as true zero activity.

## Fallback matrix when Postgres is stale or sparse

| Need | First choice | If stale | If still unavailable |
| --- | --- | --- | --- |
| Reliability trend | `ops_sentry_*` rollups | Sentry MCP | Use Railway logs for current symptoms and say historical Sentry rollups are stale |
| Spend and model usage | `finance_*` rollups | upstream vendor surfaces | Say the spend section is unavailable from Postgres |
| Event inventory | `events` | n/a | If `events` is present, this remains live even when rollups are stale |
| Event or poster popularity | none in current Postgres schema | Cloudflare path mix only as traffic context | Say popularity is unavailable rather than inferring it |

## Query recipes

### Event inventory

```bash
psql "${DATABASE_URL}" -X -v ON_ERROR_STOP=1 -c "
select
  count(*) as total_events,
  count(*) filter (where event_datetime >= now()) as upcoming_events,
  count(distinct poster_id) as posters_with_events
from events;
"
```

### Upcoming event concentration

```bash
psql "${DATABASE_URL}" -X -v ON_ERROR_STOP=1 -c "
select coalesce(location, '(unknown)') as location,
       count(*) filter (where event_datetime >= now()) as upcoming_events
from events
group by 1
order by upcoming_events desc, location asc
limit 10;
"
```

### Reliability rollups

```bash
psql "${DATABASE_URL}" -X -v ON_ERROR_STOP=1 -c "
select day, project_slug, error_events_count, transaction_events_count
from ops_sentry_project_stats_daily
where day >= date '2026-03-01' and day < date '2026-03-08'
order by day, project_slug;
"
```

```bash
psql "${DATABASE_URL}" -X -v ON_ERROR_STOP=1 -c "
select day, issue_id, title, count, user_count, level, is_unresolved, last_seen
from ops_sentry_top_issues_daily
where day >= date '2026-03-01' and day < date '2026-03-08'
order by day desc, count desc
limit 50;
"
```

### Cost trends

```bash
psql "${DATABASE_URL}" -X -v ON_ERROR_STOP=1 -c "
select day, vendor, service, cost_usd
from finance_costs_daily
where day >= date '2026-03-01' and day < date '2026-03-08'
order by day, vendor, service;
"
```

```bash
psql "${DATABASE_URL}" -X -v ON_ERROR_STOP=1 -c "
select day, model, requests, total_tokens, cost_usd
from finance_openrouter_usage_daily
where day >= date '2026-03-01' and day < date '2026-03-08'
order by day, model;
"
```

### Poster and API cost detail

```bash
psql "${DATABASE_URL}" -X -v ON_ERROR_STOP=1 -c "
select poster_id, total_cost_usd, llm_cost_usd, last_updated
from poster_costs
order by last_updated desc
limit 25;
"
```

```bash
psql "${DATABASE_URL}" -X -v ON_ERROR_STOP=1 -c "
select created_at, poster_id, provider, model, cost_usd, success
from api_call_metrics
order by created_at desc
limit 50;
"
```

### Unsupported product-metrics call

```text
Primary source: none
Freshness: self-rolled telemetry and GA-derived acquisition tables are retired
Metric: active users, searches, zero-result rate, acquisition, geo/device mix, and page popularity
Result: unavailable by design until a new trusted source is introduced
Caveat: do not substitute Cloudflare request counts as product-user truth
```

## Notes

- Cloudflare request counts are not equal to Postgres user/session concepts.
- Self-rolled telemetry and GA-derived acquisition tables are retired and should not be reintroduced without an explicit replacement plan.

---
owner: platform
last_verified: 2026-03-11
---

# Postgres Observability

Use Railway Postgres as the canonical normalized query plane for product usage, acquisition, reliability rollups, and cost trends.

## Preflight

```bash
test -n "${DATABASE_URL}"
psql "${DATABASE_URL}" -X -v ON_ERROR_STOP=1 -c 'select now();'
```

Prefer read-only credentials. Use `-X` on every call to avoid user-local `psqlrc` side effects.

## Source-of-truth map

| Metric family | Primary table | Class | Freshness check | Caveat |
| --- | --- | --- | --- | --- |
| Product event stream | `search_telemetry` | live raw | `max(created_at)` | 90-day retention only |
| Daily product KPIs | `telemetry_rollup_daily` | external-sync rollup | `max(day)` plus `telemetry_sync_state` | documented with no active in-repo writer |
| Top queries | `telemetry_rollup_top_queries_daily` | external-sync rollup | `max(day)` | bounded top-N only |
| Top posters | `telemetry_rollup_top_posters_weekly` | external-sync rollup | `max(week_start)` | bounded top-N only |
| Rollup freshness | `telemetry_sync_state` | sync metadata | singleton row | latest only |
| Reliability trend | `ops_sentry_project_stats_daily` | external-sync rollup | `max(day)` | not as fresh as Sentry MCP |
| Top Sentry issues | `ops_sentry_top_issues_daily` | external-sync rollup | `max(day)` | cached summary only |
| Unified cost trend | `finance_costs_daily` | external-sync rollup | `max(day)` | daily granularity |
| Model usage trend | `finance_openrouter_usage_daily` | external-sync rollup | `max(day)` | daily granularity |
| Acquisition | `ga_daily_acquisition` | external-sync rollup | `max(day)` | GA sessions/users, not edge traffic |
| Geo and device | `ga_daily_geo_device` | external-sync rollup | `max(day)` | GA semantics apply |
| Per-poster API cost | `api_call_metrics` | live detailed | `max(created_at)` | per-poster, not normalized daily trend |

## Shared freshness audit

Run this before trusting any rollup table:

```bash
psql "${DATABASE_URL}" -X -v ON_ERROR_STOP=1 -c "
select
  (select max(day) from telemetry_rollup_daily) as telemetry_day,
  (select max(day) from ga_daily_acquisition) as ga_day,
  (select max(day) from ops_sentry_project_stats_daily) as sentry_day,
  (select max(day) from finance_costs_daily) as finance_day,
  (select last_success_at from telemetry_sync_state where id = 1) as telemetry_last_success_at;
"
```

Interpretation:

- if `last_success_at` is stale or null, treat rollups as suspect
- if `max(day)` trails the requested window, say so explicitly
- when rollups are stale, fall back to raw `search_telemetry` or upstream systems

## Raw vs rollup rules

- Use `search_telemetry` for event-level investigation and raw search-quality checks.
- Use `telemetry_rollup_daily` for stable daily KPI comparisons.
- Use GA rollups for acquisition, sessions, geo, and device questions.
- Use `ops_sentry_*` only for historical summaries, not live incident response.
- Use `finance_*` for cost trend reporting, not for exact invoice reconciliation.

## Query recipes

### Active users and product KPIs

```bash
psql "${DATABASE_URL}" -X -v ON_ERROR_STOP=1 -c "
select day, active_users, searches, views, likes, uploads_completed, auth_completed,
       zero_result_searches, total_searches
from telemetry_rollup_daily
where day >= date '2026-03-01' and day < date '2026-03-08'
order by day;
"
```

### Zero-result rate

```bash
psql "${DATABASE_URL}" -X -v ON_ERROR_STOP=1 -c "
select day,
       zero_result_searches,
       total_searches,
       round(100.0 * zero_result_searches / nullif(total_searches, 0), 2) as zero_result_rate_pct
from telemetry_rollup_daily
where day >= date '2026-03-01' and day < date '2026-03-08'
order by day;
"
```

### Raw search failures from `search_telemetry`

```bash
psql "${DATABASE_URL}" -X -v ON_ERROR_STOP=1 -c "
select date_trunc('hour', created_at) as hour,
       count(*) filter (where event_name = 'search_submitted') as searches,
       count(*) filter (where status = 'error') as search_errors,
       count(*) filter (where event_name = 'search_submitted' and coalesce(results_count, 0) = 0) as zero_result_searches
from search_telemetry
where created_at >= timestamptz '2026-03-01T00:00:00Z'
  and created_at < timestamptz '2026-03-08T00:00:00Z'
group by 1
order by 1;
"
```

### Top queries

```bash
psql "${DATABASE_URL}" -X -v ON_ERROR_STOP=1 -c "
select day, query, search_count, unique_searchers
from telemetry_rollup_top_queries_daily
where day >= date '2026-03-01' and day < date '2026-03-08'
order by day desc, search_count desc
limit 50;
"
```

### Top posters

```bash
psql "${DATABASE_URL}" -X -v ON_ERROR_STOP=1 -c "
select week_start, poster_id, views, likes, unique_viewers
from telemetry_rollup_top_posters_weekly
where week_start >= date '2026-02-17'
order by week_start desc, views desc
limit 50;
"
```

### Acquisition by source, medium, campaign

```bash
psql "${DATABASE_URL}" -X -v ON_ERROR_STOP=1 -c "
select day, source, medium, campaign, sessions, active_users, new_users,
       engaged_sessions, avg_session_duration
from ga_daily_acquisition
where day >= date '2026-03-01' and day < date '2026-03-08'
order by day, sessions desc;
"
```

### Geo and device mix

```bash
psql "${DATABASE_URL}" -X -v ON_ERROR_STOP=1 -c "
select day, country, region, device_category, sessions, active_users, new_users
from ga_daily_geo_device
where day >= date '2026-03-01' and day < date '2026-03-08'
order by day, sessions desc;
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
select day, vendor, service, cost_usd, currency
from finance_costs_daily
where day >= date '2026-03-01' and day < date '2026-03-08'
order by day, vendor, service;
"
```

```bash
psql "${DATABASE_URL}" -X -v ON_ERROR_STOP=1 -c "
select day, model, requests, prompt_tokens, completion_tokens, total_tokens, cost_usd, cache_hit_rate
from finance_openrouter_usage_daily
where day >= date '2026-03-01' and day < date '2026-03-08'
order by day, cost_usd desc;
"
```

### Per-poster API cost detail

```bash
psql "${DATABASE_URL}" -X -v ON_ERROR_STOP=1 -c "
select poster_id, run_id, stage, provider, model, cost_usd, tokens_input, tokens_output, duration_ms, success
from api_call_metrics
where id is not null
order by run_id desc, poster_id desc
limit 100;
"
```

## Caveats

- `search_telemetry.user_id` is legacy/unused; user analysis is anon-id and rollup driven.
- Raw telemetry retention is limited to 90 days.
- Multiple rollup tables are documented as having no active in-repo writer; always include freshness evidence.
- `ga_daily_*` answers sessions and acquisition, not Cloudflare edge requests.
- `ops_sentry_*` is cached reliability context, not live incident truth.

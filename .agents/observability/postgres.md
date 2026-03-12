---
owner: platform
last_verified: 2026-03-12
---

# Postgres Observability

Use this guide only after `lp-obs report infra` or `lp-obs postgres ...` marks the Postgres section invalid, stale, unavailable, or in need of raw SQL detail.

## CLI-first path

- Broad production asks start with `lp-obs report infra`.
- Focused follow-up stays inside the CLI first:

  ```bash
  ./bin/lp-obs postgres validate --profile production --format json
  ./bin/lp-obs postgres freshness --profile production --format json
  ./bin/lp-obs postgres events --profile production --format json
  ```

Use raw SQL only if those commands still leave the question unresolved.

## Target rule

For production observability, begin from the Railway production DB context. Do not trust a shell-level `DATABASE_URL` until it has been validated against the Local Pulse app tables.

Prefer read-only credentials. Use `-X` on every call to avoid local `psqlrc` side effects.

Preferred prod-first fallback workflow:

```bash
railway status --json | jq
railway connect Postgres-DMF1 --environment production
```

Use the actual production DB service name from Railway if it differs from `Postgres-DMF1`.

## Raw fallback validation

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

- if any `to_regclass(...)` check is `null`, stop and fix the target before trusting any query
- if the Local Pulse core tables are missing, you are on the wrong database
- if the connection target came from an ambient local `DATABASE_URL`, treat it as suspect until it passes validation
- if the URL points at `*.railway.internal` and fails from the local shell, use Railway's DB bridge from [railway.md](railway.md)

## Source-of-truth map

| Metric family | Primary table | Class | Freshness check | Caveat |
| --- | --- | --- | --- | --- |
| Event inventory | `events` | live relational | `max(event_datetime)` | inventory count, not popularity |
| Event write activity | `events` | live relational | `max(created_at)`, `max(updated_at)` when present | depends on audit columns being populated |
| Event distribution | `events` | live relational | n/a | location/type breakdowns are operational metadata, not user demand |
| Auth user creation proxy | `auth.users` | live relational | `max(created_at)` | new-user creation only, not active-user truth |

## Raw fallback freshness audit

Run this before trusting event inventory recency:

```bash
psql "${DATABASE_URL}" -X -v ON_ERROR_STOP=1 -c "
select
  max(created_at) as max_created_at,
  max(updated_at) as max_updated_at,
  max(event_datetime) as max_event_datetime
from events;
"
```

Interpretation:

- if `max_created_at` or `max_updated_at` trail the requested window, say so explicitly
- `event_datetime` tells you the furthest scheduled event date, not when the record was written
- if audit columns are missing or null, do not infer recent write activity

## Rules

- Use `events` for inventory and upcoming supply questions.
- Use Postgres for event freshness only after the target passes validation.
- Active users, search quality, acquisition, geo/device mix, page popularity, spend, model usage, and historical reliability rollups are unsupported from Postgres in the current schema head.
- Cost-tracking tables and stale observability rollups were removed by `20260312130000_drop_cost_and_stale_observability_rollups.sql`; do not reference them as fallback surfaces.
- If a query returns zero rows or all-null aggregates for the requested window, check the validation and freshness queries before reporting true zero activity.

## Raw fallback matrix when Postgres is sparse

| Need | First choice | If unavailable | If still unavailable |
| --- | --- | --- | --- |
| Event inventory | `./bin/lp-obs postgres events` | raw `events` SQL | Say event inventory is unavailable from Postgres |
| Event freshness | `./bin/lp-obs postgres freshness` | raw freshness SQL | Say recent-write activity is unavailable rather than inferring it |
| Reliability trend | `./bin/lp-obs sentry ...` | Railway logs for current symptoms | Say historical reliability rollups are unavailable from Postgres |
| Spend and model usage | upstream vendor surfaces | none | Say the spend section is unavailable from Postgres |
| Event or poster popularity | none in current Postgres schema | Cloudflare path mix only as traffic context | Say popularity is unavailable rather than inferring it |

## Raw query recipes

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

### Recent event writes

```bash
psql "${DATABASE_URL}" -X -v ON_ERROR_STOP=1 -c "
select
  count(*) filter (where created_at >= now() - interval '24 hours') as created_last_24h,
  count(*) filter (where updated_at >= now() - interval '24 hours') as updated_last_24h,
  max(created_at) as max_created_at,
  max(updated_at) as max_updated_at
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

### Event field coverage

```bash
psql "${DATABASE_URL}" -X -v ON_ERROR_STOP=1 -c "
select
  count(*) as total_events,
  count(*) filter (where title is not null and btrim(title) <> '') as with_title,
  count(*) filter (where description is not null and btrim(description) <> '') as with_description,
  count(*) filter (where location is not null and btrim(location) <> '') as with_location,
  count(*) filter (where performers is not null and cardinality(performers) > 0) as with_performers,
  count(*) filter (where pricing is not null) as with_pricing
from events;
"
```

### Unsupported product-metrics call

```text
Primary source: none
Freshness: Postgres no longer carries cost-tracking or historical observability rollups
Metric: active users, searches, zero-result rate, acquisition, geo/device mix, page popularity, spend, model usage, historical reliability
Result: unavailable by design until a new trusted source is introduced
Caveat: do not substitute Cloudflare request counts as product-user truth
```

## Notes

- Cloudflare request counts are not equal to Postgres user/session concepts.
- Self-rolled telemetry, GA-derived acquisition tables, cost-tracking tables, and stale observability rollups are retired and should not be reintroduced without an explicit replacement plan.

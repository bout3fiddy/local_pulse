---
owner: platform
last_verified: 2026-03-12
---

# Observability Provider Fallbacks

Use this guide only after `./bin/lp-obs report infra` or a focused `./bin/lp-obs <provider> ...` command marks a section unavailable, sampled, contradictory, or too coarse for the question.

The default path is still:

```bash
./bin/lp-obs report infra --profile production --last <complete-window> --compare previous --format json
```

## Shared rules

- Do not restart a full manual provider sweep. Open only the provider section that the CLI flagged.
- Keep the same explicit complete window the CLI used.
- Do not answer from memory.
- For Postgres, do not trust an ambient `DATABASE_URL` until it validates against `public.posters`, `public.events`, and `public.entities`.
- Treat dashboards as last-resort inspection surfaces unless the product area is dashboard-only.

## Railway

Use Railway fallback only for raw service status, deploy, log, or DB-bridge detail after the CLI path is insufficient.

Authoritative for:

- service health
- deployment correlation
- runtime logs
- database bridge into Postgres

Preflight:

```bash
railway --version
railway whoami --json
railway status --json
```

Raw checks:

```bash
railway service status --all --json | jq
railway deployment list --service frontend --environment production --limit 10 --json | jq
railway deployment list --service enrichment-worker --environment production --limit 10 --json | jq
railway deployment list --service queue-worker --environment production --limit 10 --json | jq
railway logs --service frontend --environment production --lines 200 --json | jq
railway logs --service enrichment-worker --environment production --lines 200 --json | jq
railway logs --service queue-worker --environment production --lines 200 --json | jq
```

Database bridge:

```bash
railway connect Postgres-DMF1 --environment production
```

Notes:

- Use the actual DB service name from `railway status --json` if it differs from `Postgres-DMF1`.
- Runtime URLs that point at `*.railway.internal` may fail from the local shell; use the Railway bridge instead of forcing local resolution.
- Repeated frontend `POST /mcp` `404` lines can be noise unless they correlate with user-facing failures or deploy drift.

## Cloudflare

Use Cloudflare fallback only for raw GraphQL inspection or browser-facing corroboration after `lp-obs cloudflare ...` leaves the question unresolved.

Authoritative for:

- edge request volume
- path, country, and referrer mix
- edge 5xx trends
- cache behavior

Preflight:

```bash
wrangler whoami
test -n "${CLOUDFLARE_API_TOKEN}"
test -n "${CLOUDFLARE_ACCOUNT_ID}"
test -n "${CLOUDFLARE_ZONE_ID}"
```

GraphQL sanity check:

```bash
payload="$(jq -n \
  --arg zone "${CLOUDFLARE_ZONE_ID}" \
  '{query: "{ viewer { zones(filter: { zoneTag: \"" + $zone + "\" }) { requests: httpRequestsAdaptiveGroups(limit: 1) { count } } } }"}'
)"

curl -sS https://api.cloudflare.com/client/v4/graphql \
  -H "Authorization: Bearer ${CLOUDFLARE_API_TOKEN}" \
  -H "Content-Type: application/json" \
  --data "${payload}" | jq
```

Raw checks:

```bash
payload="$(jq -n \
  --arg zone "${CLOUDFLARE_ZONE_ID}" \
  --arg start "2026-03-10T00:00:00Z" \
  --arg end "2026-03-11T00:00:00Z" \
  '{
    query: "{ viewer { zones(filter: { zoneTag: \"" + $zone + "\" }) { requests: httpRequestsAdaptiveGroups(limit: 1, filter: { datetime_geq: \"" + $start + "\", datetime_lt: \"" + $end + "\" }) { count sum { visits edgeResponseBytes } } } } }"
  }'
)"

curl -sS https://api.cloudflare.com/client/v4/graphql \
  -H "Authorization: Bearer ${CLOUDFLARE_API_TOKEN}" \
  -H "Content-Type: application/json" \
  --data "${payload}" | jq '.data.viewer.zones[0].requests'
```

```bash
payload="$(jq -n \
  --arg zone "${CLOUDFLARE_ZONE_ID}" \
  --arg start "2026-03-10T00:00:00Z" \
  --arg end "2026-03-11T00:00:00Z" \
  '{
    query: "{ viewer { zones(filter: { zoneTag: \"" + $zone + "\" }) { errors: httpRequestsAdaptiveGroups(limit: 20, orderBy: [count_DESC], filter: { datetime_geq: \"" + $start + "\", datetime_lt: \"" + $end + "\", edgeResponseStatus_geq: 500 }) { count dimensions { clientRequestPath edgeResponseStatus } } } } }"
  }'
)"

curl -sS https://api.cloudflare.com/client/v4/graphql \
  -H "Authorization: Bearer ${CLOUDFLARE_API_TOKEN}" \
  -H "Content-Type: application/json" \
  --data "${payload}" | jq '.data.viewer.zones[0].errors'
```

Notes:

- `wrangler whoami` is not enough for analytics access.
- If Cloudflare returns `invalid zone filter`, inspect the rendered payload before assuming the zone ID is wrong.
- Use `jq -n` or another explicit renderer for payloads; do not rely on fragile heredoc interpolation.
- Web Analytics and Observatory are corroboration surfaces, not the primary structured traffic source.

## Postgres

Use Postgres fallback only for raw validation, freshness, or inventory SQL after `lp-obs postgres ...` is insufficient.

Start from Railway production DB context, not from an unvalidated shell URL.

Validation:

```bash
psql "${DATABASE_URL}" -X -v ON_ERROR_STOP=1 -c "
select current_database(), current_user, current_schema();
select
  to_regclass('public.posters') as posters_table,
  to_regclass('public.events') as events_table,
  to_regclass('public.entities') as entities_table;
"
```

Freshness:

```bash
psql "${DATABASE_URL}" -X -v ON_ERROR_STOP=1 -c "
select
  max(created_at) as max_created_at,
  max(updated_at) as max_updated_at,
  max(event_datetime) as max_event_datetime
from events;
"
```

Inventory:

```bash
psql "${DATABASE_URL}" -X -v ON_ERROR_STOP=1 -c "
select
  count(*) as total_events,
  count(*) filter (where event_datetime >= now()) as upcoming_events,
  count(distinct poster_id) as posters_with_events
from events;
"
```

Recent writes:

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

Notes:

- If any `to_regclass(...)` check is `null`, stop. You are on the wrong database even if the connection succeeds.
- Use `-X` to avoid local `psqlrc` side effects.
- Event inventory is not page popularity.
- Active users, acquisition, popularity, spend, and historical rollups are unavailable from the current Postgres schema head.

## Sentry

Use Sentry fallback only for specialist issue/trace actions, MCP RCA, or CLI auth and release checks after `lp-obs sentry ...` is insufficient.

Prefer MCP for deep drill-down:

- `get_issue_details`
- `search_issue_events`
- `get_issue_tag_values`
- `search_events`
- `get_trace_details`
- `analyze_issue_with_seer`
- `update_issue`

Keep first MCP requests narrow:

- one org and project
- a complete 1-hour or 24-hour window
- small limits, usually `5` to `10`

CLI preflight:

```bash
sentry-cli --version
test -n "${SENTRY_AUTH_TOKEN}"
test -n "${SENTRY_ORG}"
test -n "${SENTRY_PROJECT}"
sentry-cli info
```

Release fallback:

```bash
sentry-cli releases list --org "${SENTRY_ORG}" --project "${SENTRY_PROJECT}"
sentry-cli releases info --org "${SENTRY_ORG}" <release>
```

Notes:

- Do not block the entire observability update on one heavy MCP query. Shrink the window or limit and continue the broader sweep.
- Keep `sentry-cli` for auth and release-oriented fallback, not for the primary reporting path.
- If the environment uses a region-specific or self-hosted Sentry URL, preserve that explicit base URL in follow-up calls.

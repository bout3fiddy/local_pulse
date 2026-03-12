---
owner: platform
last_verified: 2026-03-12
---

# Cloudflare Observability

Use this guide only after `lp-obs report infra` or `lp-obs cloudflare ...` marks the Cloudflare section unavailable, sampled, contradictory, or in need of a raw query.

## CLI-first path

- Broad production asks start with `lp-obs report infra`.
- Focused follow-up stays inside the CLI first:

  ```bash
  ./bin/lp-obs cloudflare traffic --profile production --last <window> --format json
  ./bin/lp-obs cloudflare edge-errors --profile production --last <window> --format json
  ```

Use raw GraphQL or dashboard inspection only if those commands still leave the question unresolved.

## What Cloudflare is authoritative for

- edge request volume
- path, country, and referrer mix
- cache behavior
- edge 5xx trends
- browser-facing performance corroboration

Cloudflare is not the primary source for real users, acquisition quality, search quality, backend health, or deep issue diagnosis.

## Raw fallback source order

1. GraphQL Analytics API for edge traffic and dimension breakdowns.
2. Web Analytics or Observatory for browser-performance corroboration that the CLI does not expose yet.
3. `wrangler` only for auth or account context checks. Local Pulse does not run on Workers today, so `wrangler tail` is not part of the runtime path.

## Raw fallback preflight

Open [installation.md](installation.md) first, then run:

```bash
wrangler whoami
test -n "${CLOUDFLARE_API_TOKEN}"
test -n "${CLOUDFLARE_ACCOUNT_ID}"
test -n "${CLOUDFLARE_ZONE_ID}"
```

`wrangler whoami` is not enough for GraphQL analytics. Treat the explicit token, account ID, and zone ID env vars as required even when Wrangler CLI auth is healthy.

Before attempting raw GraphQL queries, prove that the current token can read analytics for the configured zone:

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

- if the request succeeds, Cloudflare traffic is available for the report
- if Cloudflare returns an auth or permission error, the token is missing the required analytics scope for this account or zone
- if Cloudflare returns `invalid zone filter`, inspect the rendered payload first, then verify the zone ID
- if this preflight fails, mark the traffic section unavailable immediately instead of discovering the failure in the middle of the report

## Shell-safety rule

When building GraphQL payloads:

- do not use a quoted heredoc such as `<<'EOF'` if you expect shell env vars like `${CLOUDFLARE_ZONE_ID}` to expand
- prefer `jq -n` or an intentionally unquoted heredoc for JSON payload construction
- if Cloudflare returns `invalid zone filter`, inspect the rendered payload first before assuming the zone ID is wrong

## Raw fallback query patterns

Use the same explicit window that the CLI used.

### Traffic sanity check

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

### Edge 5xx sanity check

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

Only extend these raw queries to countries, paths, referrers, or cache status after the CLI has already told you the Cloudflare section is the right place to drill down.

## Freshness and caveats

- GraphQL traffic is the canonical structured source for edge requests.
- Web Analytics and Observatory are fallback-only browser-performance corroboration surfaces here.
- Visits and page views are not the same as requests.
- Cloudflare edge traffic is not equal to Local Pulse active users.
- `wrangler` is useful for auth and account context, not as the main analytics client.
- An `invalid zone filter` response is often a shell-rendering mistake, not necessarily a bad zone ID.

## Fallback order

1. `./bin/lp-obs cloudflare ...`
2. Raw GraphQL queries for the specific unavailable or contradictory section.
3. Web Analytics or Observatory only for browser-facing corroboration the CLI does not expose.

---
owner: platform
last_verified: 2026-03-11
---

# Cloudflare Observability

Use Cloudflare for edge request volume, country/path/referrer shifts, and browser-facing performance corroboration.

## Use and do not use

Use Cloudflare when the question is:

- is traffic up or down?
- which paths, countries, or referrers changed?
- did cache behavior change?
- is browser and page-load performance worse?

Do not use Cloudflare as the primary source for:

- real users, active users, or acquisition quality
- product search quality or zero-result rate
- backend service health
- Sentry issue diagnosis

## Source order

1. GraphQL Analytics API for edge traffic and dimension breakdowns.
2. Cloudflare Web Analytics for visits, page views, and browser performance trends.
3. Cloudflare Observatory for performance diagnosis and Core Web Vitals corroboration.
4. `wrangler` only for auth/context checks. Local Pulse does not run on Workers today, so `wrangler tail` is not part of the normal runtime path.

## Preflight

Open [installation.md](installation.md) first, then run:

```bash
wrangler whoami
test -n "${CLOUDFLARE_API_TOKEN}"
test -n "${CLOUDFLARE_ACCOUNT_ID}"
test -n "${CLOUDFLARE_ZONE_ID}"
```

`wrangler whoami` is not enough for GraphQL analytics. Treat the explicit token, account ID, and zone ID env vars as required even when Wrangler CLI auth is healthy.

Before attempting the traffic section, prove that the current token can read analytics for the configured zone:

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

Interpretation:

- if the request succeeds, Cloudflare traffic is available for the report
- if Cloudflare returns an auth or permission error, the token is missing the required analytics scope for this account or zone
- if Cloudflare returns `invalid zone filter`, inspect the rendered payload first, then verify the zone ID
- if this preflight fails, mark the traffic section unavailable immediately instead of discovering the failure in the middle of the report

## Primary structured workflow: GraphQL Analytics API

Endpoint:

```bash
https://api.cloudflare.com/client/v4/graphql
```

Headers:

```bash
-H "Authorization: Bearer ${CLOUDFLARE_API_TOKEN}"
-H "Content-Type: application/json"
```

## Shell-safety rule

When building GraphQL payloads:

- do not use a quoted heredoc such as `<<'EOF'` if you expect shell env vars like `${CLOUDFLARE_ZONE_ID}` to expand
- prefer `jq -n` or an intentionally unquoted heredoc for JSON payload construction
- if Cloudflare returns `invalid zone filter`, inspect the rendered payload first before assuming the zone ID is wrong

Quick sanity-check pattern:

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

### Requests by hour

```bash
curl -sS https://api.cloudflare.com/client/v4/graphql \
  -H "Authorization: Bearer ${CLOUDFLARE_API_TOKEN}" \
  -H "Content-Type: application/json" \
  --data @- <<EOF | jq '.data.viewer.zones[0].series'
{
  "query": "{ viewer { zones(filter: { zoneTag: \\\"${CLOUDFLARE_ZONE_ID}\\\" }) { series: httpRequestsAdaptiveGroups(limit: 168, orderBy: [datetimeHour_ASC], filter: { datetime_geq: \\\"2026-03-01T00:00:00Z\\\", datetime_lt: \\\"2026-03-08T00:00:00Z\\\" }) { dimensions { datetimeHour } count sum { visits edgeResponseBytes } } } } }"
}
EOF
```

Use this for:

- request trend comparisons
- traffic up/down calls
- confirming whether a deploy spike is traffic-related or runtime-related

### Top countries

```bash
curl -sS https://api.cloudflare.com/client/v4/graphql \
  -H "Authorization: Bearer ${CLOUDFLARE_API_TOKEN}" \
  -H "Content-Type: application/json" \
  --data @- <<EOF | jq '.data.viewer.zones[0].countries'
{
  "query": "{ viewer { zones(filter: { zoneTag: \\\"${CLOUDFLARE_ZONE_ID}\\\" }) { countries: httpRequestsAdaptiveGroups(limit: 20, orderBy: [count_DESC], filter: { datetime_geq: \\\"2026-03-01T00:00:00Z\\\", datetime_lt: \\\"2026-03-08T00:00:00Z\\\" }) { dimensions { clientCountryName } count sum { visits } } } } }"
}
EOF
```

### Top paths

```bash
curl -sS https://api.cloudflare.com/client/v4/graphql \
  -H "Authorization: Bearer ${CLOUDFLARE_API_TOKEN}" \
  -H "Content-Type: application/json" \
  --data @- <<EOF | jq '.data.viewer.zones[0].paths'
{
  "query": "{ viewer { zones(filter: { zoneTag: \\\"${CLOUDFLARE_ZONE_ID}\\\" }) { paths: httpRequestsAdaptiveGroups(limit: 20, orderBy: [count_DESC], filter: { datetime_geq: \\\"2026-03-01T00:00:00Z\\\", datetime_lt: \\\"2026-03-08T00:00:00Z\\\" }) { dimensions { clientRequestPath } count sum { edgeResponseBytes } } } } }"
}
EOF
```

### Cache-status mix

```bash
curl -sS https://api.cloudflare.com/client/v4/graphql \
  -H "Authorization: Bearer ${CLOUDFLARE_API_TOKEN}" \
  -H "Content-Type: application/json" \
  --data @- <<EOF | jq '.data.viewer.zones[0].cache'
{
  "query": "{ viewer { zones(filter: { zoneTag: \\\"${CLOUDFLARE_ZONE_ID}\\\" }) { cache: httpRequestsAdaptiveGroups(limit: 20, orderBy: [count_DESC], filter: { datetime_geq: \\\"2026-03-01T00:00:00Z\\\", datetime_lt: \\\"2026-03-08T00:00:00Z\\\" }) { dimensions { cacheStatus } count } } } }"
}
EOF
```

### Referrer mix

```bash
curl -sS https://api.cloudflare.com/client/v4/graphql \
  -H "Authorization: Bearer ${CLOUDFLARE_API_TOKEN}" \
  -H "Content-Type: application/json" \
  --data @- <<EOF | jq '.data.viewer.zones[0].referrers'
{
  "query": "{ viewer { zones(filter: { zoneTag: \\\"${CLOUDFLARE_ZONE_ID}\\\" }) { referrers: httpRequestsAdaptiveGroups(limit: 20, orderBy: [count_DESC], filter: { datetime_geq: \\\"2026-03-01T00:00:00Z\\\", datetime_lt: \\\"2026-03-08T00:00:00Z\\\" }) { dimensions { clientRefererHost } count } } } }"
}
EOF
```

## Browser-performance workflow

Use Cloudflare Web Analytics and Observatory when the question is browser-facing:

- visits vs page views
- page-load performance
- CWV trend changes
- a suspected frontend regression that does not yet show as backend stress

Rules:

- Treat Web Analytics and Observatory as dashboard-first surfaces unless you already have a machine-readable export path for the account.
- Report them as browser-performance corroboration, not as product-user truth.
- If Web Analytics and the rest of the stack disagree, keep requests on the Cloudflare side and call out that Local Pulse does not currently maintain a first-party user analytics source.

## Bot traffic

- If the account exposes bot/security analytics programmatically, use that structured surface.
- If not, use Cloudflare dashboard security analytics as a documented fallback and say that bot traffic is dashboard-only in this environment.
- Never infer bot traffic from raw request volume alone.

## Freshness and caveats

- GraphQL traffic is the canonical structured source for edge requests.
- Web Analytics can differ from GraphQL because visits/page views are not the same as requests.
- Ad blockers, browser privacy settings, and SPA hash routing can affect Web Analytics.
- Cloudflare edge traffic is not equal to Local Pulse active users.
- `wrangler` is useful for auth and account context, not as the main analytics client.
- An `invalid zone filter` response is often a shell-rendering mistake, not necessarily a bad zone ID.

## Fallback order

1. Cloudflare GraphQL for structured traffic questions.
2. Web Analytics or Observatory for browser/performance corroboration.
3. Railway and Sentry only after you confirm the issue is not purely traffic or browser-side.

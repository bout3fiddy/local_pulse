# Local Pulse — Dogfood Test Menu

A repeatable catalogue of probes an agent (or a human) can run against the
local dev stack to exercise the TypeScript backend + SPA. It is not a
replacement for unit tests — it exists to shake loose integration bugs
(shape drift, SQL-cast errors, route-order surprises, schema/frontend
divergence) that only surface when the whole stack runs together.

Each test bullet is self-contained: it states what it hits, the
expected result, and (where useful) the shell/JS probe. Group count =
100+.

---

## 0. Boot the stack

```bash
./scripts/local/start.sh
```

This sets `LOCAL_MODE=true` + `AUTH_BYPASS=true`, spins up Postgres
(`55432`) and MinIO (`9000`), then runs the Hono backend on `:8080`
and Vite on `:3000`.

- Confirm the API log prints `SECURITY WARNING: Auth bypass is ACTIVE
  (LOCAL_MODE)` — that line is the canary that the bypass env vars
  reached the backend process.
- Confirm `curl -s localhost:8080/health` returns `{"status":"ok",...}`.
- Confirm `curl -s localhost:8080/api/auth/config` returns `auth_bypass:
  true` plus a bypass user. If missing, `isTestEnv()` is probably
  accidentally true (regression of the `Bun.jest` check).

The rest of this doc assumes the proxy at `http://localhost:3000`
forwards `/api/*`, `/mcp`, `/sitemap.xml`, `/robots.txt`, `/health` to
`:8080`. Tests hit the proxy URL so cookies and same-origin behaviour
mirror production.

---

## 1. Public read surface (no auth required)

Goal: every list/detail endpoint returns 200 for normal inputs and a
well-shaped 4xx (never 500) for garbage.

1. `GET /api/events` → 200, `events` array non-empty on a seeded DB.
2. `GET /api/events?limit=1` → returns one event.
3. `GET /api/events?limit=10&offset=5` → second page.
4. `GET /api/events?city=amsterdam` → all venues in Amsterdam.
5. `GET /api/events?city=utrecht` → Utrecht only.
6. `GET /api/events?city=does-not-exist` → 200, empty array.
7. `GET /api/events?event_type=concert` → concerts only.
8. `GET /api/events?event_type=festival` → festivals only.
9. `GET /api/events?event_type=community` → community only.
10. `GET /api/events?venue=melkweg` → filtered by venue substring.
11. `GET /api/events?genre=folk` → tag filter.
12. `GET /api/events?tags=jazz,folk` → multi-tag.
13. `GET /api/events?limit=5&window_start=<now ISO>` → **hides past
    events** (regression: `window_start` was silently dropped when
    `time_intent` was null).
14. `GET /api/events?limit=5&window_start=2099-01-01T00:00:00Z` → 0
    events.
15. `GET /api/events?limit=5&window_start=1970-01-01T00:00:00Z` → all.
16. `GET /api/events?limit=5&window_start=not-a-date` → ignored, same as
    no filter.
17. `GET /api/events?limit=0` → clamped to 1.
18. `GET /api/events?limit=200` → clamped to 100.
19. `GET /api/events?limit=-1` → clamped to 1.
20. Response headers include `Cache-Control: public, max-age=...,
    stale-while-revalidate=...`.

### Detail / slug / batch

21. `GET /api/events/<valid-uuid>` → 200 `EventDetail`.
22. `GET /api/events/00000000-0000-0000-0000-000000000000` → 404.
23. `GET /api/events/not-a-uuid` → 404 (regression: used to 500 from
    `uuid=text` cast).
24. `GET /api/events/by-slug/<city-slug>--<uuid>` → 200.
25. `GET /api/events/by-slug/does-not-exist` → 404.
26. `POST /api/events/batch` `{ "poster_ids": ["<uuid>"] }` → 200 map.
27. `POST /api/events/batch` `{ "poster_ids": [] }` → 422 (min 1).
28. `POST /api/events/batch` `{ "poster_ids": ["bogus"] }` → 200 `{}`
    (non-UUIDs silently dropped, matches Python parity).
29. `POST /api/events/batch` `{ "poster_ids": [<valid>, "bogus"] }` →
    200 with only the valid entry populated.
30. `POST /api/events/batch` with 50 IDs → 422 (max 10).
31. `POST /api/events/batch` `{}` → 422 (missing `poster_ids`).

### Search (POST /api/events/search)

32. `{ query: "concert", limit: 5 }` → 200, cards include pricing +
    poster URL.
33. `{ query: "festival", limit: 5, time_intent: "upcoming" }` →
    upcoming only.
34. `{ query: "", limit: 5 }` → 422 (query required unless filters).
35. `{ query: "x".repeat(500) }` → 422 (exceeds max length).
36. `{ query: "music", time_intent: "weekend", timezone:
    "Europe/Amsterdam" }` → weekend window.
37. `{ query: "foo", timezone: "Europe/Amsterdam" }` (no time_intent) →
    422 (timezone requires time_intent).
38. `{ query: "foo", time_intent: "upcoming", timezone: "Not/AReal" }`
    → 422.
39. `{ query: "concert", city: "amsterdam" }` → Amsterdam-scoped
    results.
40. `{}` → 422.

### Likes

41. `POST /api/events/likes/batch` `{ "poster_ids": [<uuid>, <uuid>] }`
    → 200 with per-id boolean map (regression: cast to `::uuid[]` was
    missing).
42. `POST /api/events/likes/batch` `{ "poster_ids": [] }` → 200 empty.
43. `GET /api/events/<uuid>/like` → 200 `{ "liked": false, "count": 0
    }` (unauthed with bypass → bypass user).
44. `POST /api/events/<uuid>/like` → 200 toggles on.
45. `POST /api/events/<uuid>/like` (again) → 200 toggles off.
46. Navigate `http://localhost:3000/` and watch network: each row
    above the fold fires `POST /api/events/likes/batch`; all 200.

---

## 2. Auth-gated surface (relies on LOCAL_MODE bypass)

All of these should return 200 because the bypass middleware attaches a
synthetic user. Useful sanity check: `/api/users/me` returns the bypass
email from `AUTH_BYPASS_USER_EMAIL`.

47. `GET /api/users/me` → 200.
48. `POST /api/users/onboarding/prompted` → 200.
49. `GET /api/reviewer/status` → 200.
50. `GET /api/cli/tokens` → 200 array (empty unless tokens created).
51. `GET /api/my-posters` → 200 list of bypass user's posters.
52. `GET /api/poster/<valid-uuid>/can-edit` → 200 `{ can_edit: ... }`.
53. `GET /api/poster/<valid-uuid>/status` → 200.
54. `GET /api/poster/<non-uuid>/can-edit` → 400/404 (not 500).

---

## 3. Drafts CRUD + media + publish

Drafts are where the most surface area lives. Happy path + non-UUID
edges + publish bork cases.

### CRUD

55. `GET /api/drafts` → 200 list of bypass user's drafts.
56. `GET /api/drafts/<valid-uuid>` → 200 draft payload (with primary
    media URL).
57. `GET /api/drafts/bogus` → 404 (regression: `uuid=text` cast crash).
58. `POST /api/drafts` `{}` → 200 new empty draft; capture `.id`.
59. `PATCH /api/drafts/<id>` `{ event_data: { title: "X", venue_name:
    "Y", entities: [] } }` → 200.
60. `PATCH /api/drafts/<id>` `{}` → 400 (no fields).
61. `DELETE /api/drafts/<id>` → 200.
62. `DELETE /api/drafts/bogus` → 404.
63. `PATCH /api/drafts/bogus` `{ ticket_url: "x" }` → 404.

### Media

64. `GET /api/drafts/<id>/media` → 200 empty array initially.
65. `GET /api/drafts/bogus/media` → 404.
66. `POST /api/drafts/<id>/media` with multipart (image/png,
    `media_type=image`, `sort_order=0`, `is_primary=true`) → 200 row,
    visible via list.
67. `PUT /api/drafts/<id>/media` with single-primary `media: [{ id,
    sort_order: 0, is_primary: true }]` → 200.
68. `PUT /api/drafts/<id>/media` with zero-primary → 400 (“One primary
    media item is required”).
69. `DELETE /api/drafts/<id>/media/<mediaId>` → 200.

### Publish

70. `POST /api/drafts/<id>/publish` with valid event_data + primary
    media present in drafts bucket → 200 `{ status: "published",
    poster_id, event_url, is_duplicate: false }`.
71. Re-publish same draft → 409 `{ detail: { code: "duplicate", details:
    { poster_id } } }` (dedupe working).
72. Publish a draft missing primary media → 400 `MissingDraftMedia`.
73. Publish a draft with legacy event_data keys (`urls`,
    `social_media`, `prices`, `language`, `venue_url`, `event_url`,
    `source_url`, `venue_address`) → 422 (pre-existing seed data
    needs cleanup — see §6). Not a port regression: Python today
    rejects these too.
74. Publish a draft whose `storage_path` does NOT exist in MinIO → 500
    (R2 copy fails). Upload a 1 KB PNG to
    `drafts/<user_id>/<key>.png` via `mc cp` first (see §6).

### Retry

75. `POST /api/drafts/<id>/retry` → 200 (synonym for publish).
76. `POST /api/drafts/bogus/retry` → 404.

---

## 4. CLI + MCP

### CLI endpoints

77. `GET /api/cli/info` → 200, includes current `CLI_VERSION`.
78. `GET /api/cli/events/search?query=concert&limit=5` → 200.
79. `GET /api/cli/events/search?query=concert&limit=5&time_intent=upcoming&timezone=Europe/Amsterdam`
    → 200.
80. `GET /api/cli/events/search?query=c&limit=5` → 422 (min query length).
81. `GET /api/cli/events/search?query=x&limit=5&time_intent=bogus` →
    422.
82. `GET /api/cli/events/<valid-uuid>` → 200.
83. `GET /api/cli/events/<valid-uuid>/editable` → 200 / 403 / 404 per
    ownership.

### MCP JSON-RPC at /mcp

84. `POST /mcp` `{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05"}}`
    → 200.
85. `POST /mcp` `{"jsonrpc":"2.0","id":2,"method":"tools/list"}` → 200
    with `tools: [{ name: "localpulse.search.events", ... }]`.
86. `POST /mcp` `{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"localpulse.search.events","arguments":{"query":"concert","city":"amsterdam"}}}`
    → 200 structured content.
87. `POST /mcp` tools/call for unknown tool → 404.
88. `POST /mcp` `{"jsonrpc":"2.0","method":"ping"}` → 404 (unsupported
    method).
89. `GET /mcp` → 200 discovery HTML/JSON.
90. `GET /mcp/health` → 200 `{service:"mcp", status:"ok"}`.

---

## 5. SEO, static, SPA fallback

91. `GET /robots.txt` → 200.
92. `GET /sitemap.xml` → 200, contains `<urlset>` + event URLs.
93. `GET /` → 200 HTML, `<title>Local Pulse</title>`.
94. `GET /dev` → 200, renders MCP + CLI dev docs.
95. `GET /publish` → 200 (redirects to publish modal on SPA).
96. `GET /privacy` → 200 noindex shell.
97. `GET /terms` → 200 noindex shell.
98. `GET /favicon.ico` → 204.
99. `GET /sw.js` → 200 (no-op worker, kills stale PWA installs).
100. `GET /api/does-not-exist` → 404 JSON.

**Note**: JSON-LD and full SSR HTML only render when the SPA dist is
built. In Vite-dev mode (port 3000) you get the raw `index.html`
template. To test SSR fully, run `cd services/public-runtime && bun
run build` and hit the backend directly on `:8080`.

---

## 6. Gotchas & cleanup helpers

### Legacy draft event_data

Pre-existing drafts carry keys dropped years ago (`prices`, `language`,
`event_url`, `venue_url`, `source_url`, `venue_address`, and per-entity
`urls`, `social_media`). Both Python and TS reject these on publish.
Strip them:

```sql
UPDATE poster_drafts SET event_data = jsonb_build_object(
  'title', event_data->'title', 'venue_name', event_data->'venue_name',
  'venue_city', event_data->'venue_city', 'event_type', event_data->'event_type',
  'description', event_data->'description',
  'tags', COALESCE(event_data->'tags','[]'::jsonb),
  'event_datetime_ranges', COALESCE(event_data->'event_datetime_ranges','[]'::jsonb),
  'performers', COALESCE(event_data->'performers','[]'::jsonb),
  'ticketing_url', event_data->'ticketing_url',
  'entities', (SELECT COALESCE(jsonb_agg(jsonb_build_object(
    'name', e->>'name', 'entity_type', e->>'entity_type',
    'description', e->'description', 'event_role', e->'event_role',
    'links', COALESCE(e->'links','[]'::jsonb))), '[]'::jsonb)
    FROM jsonb_array_elements(COALESCE(event_data->'entities','[]'::jsonb)) e))
WHERE event_data IS NOT NULL
  AND (event_data ? 'prices' OR event_data ? 'language'
       OR event_data ? 'event_url' OR event_data ? 'venue_url'
       OR event_data ? 'source_url' OR event_data ? 'venue_address'
       OR jsonb_path_exists(event_data, '$.entities[*].urls')
       OR jsonb_path_exists(event_data, '$.entities[*].social_media'));
```

### Missing MinIO object behind a draft

If a draft's `storage_path` has no matching object in the `drafts`
bucket, publish 500s on R2 copy. Seed a placeholder:

```bash
docker cp <local-png> local_pulse-minio-1:/tmp/x.png
docker exec local_pulse-minio-1 sh -c "\
  mc alias set local http://127.0.0.1:9000 minioadmin minioadmin >/dev/null; \
  mc cp /tmp/x.png local/drafts/<user-uuid>/<filename>"
```

### Dedupe 409s on re-publish

Expected: two drafts with identical title + date resolve to the same
poster. Delete the existing poster to re-publish:

```sql
DELETE FROM posters WHERE poster_id = '<uuid>';
-- CASCADE removes events + poster_media automatically.
```

### Clean up after a test run

```sql
-- drop test drafts
DELETE FROM poster_drafts WHERE user_email = 'fiddyresearch@gmail.com'
  AND event_data->>'title' LIKE 'Mock Draft%';
-- drop test events
DELETE FROM posters WHERE uploaded_by = 'fiddyresearch@gmail.com'
  AND poster_id IN (SELECT poster_id FROM events WHERE title LIKE 'Mock Draft%');
```

---

## 7. UI walkthrough (Chrome DevTools MCP or manual)

When testing via a headless browser, reload each page after hooking the
console + network listeners so you capture the first render.

1. `http://localhost:3000/` — landing feed renders, filter chips work.
2. Click a poster — navigates to `/events/<city>/e/<slug>--<uuid>/`.
3. Event detail shows hero, about, program, people, similar events.
   Similar events must **not** include past dates.
4. Like button toggles (optimistic).
5. Top-right `PUBLISH` — opens upload modal or goes to `/publish/new`
   when authed via bypass.
6. `/publish/new` — new draft form renders. Fill in title + venue +
   date, upload an image, save draft, publish.
7. `/publish/edit/<id>` — edit existing draft; add/remove media,
   reorder, change primary.
8. `/dev` — scroll through MCP docs, then CLI docs. Code blocks are
   copy-buttoned.
9. `/privacy` + `/terms` — render static copy.
10. In devtools, confirm no `/api/*` request returns 5xx across the
    flow.

---

## 8. Known limitations of local dev

- **SSR HTML** (canonical tags + JSON-LD) only renders when
  `services/public-runtime/dist/` exists. In Vite-dev mode the
  backend's SPA fallback returns `{"detail":"Frontend unavailable"}`,
  so test SSR by building and hitting `:8080` directly.
- **R2 copy on publish** fails for drafts whose primary media is not in
  MinIO. See §6.
- **Email allowlists, auth cookies, Hanko** are bypassed — the synthetic
  bypass user looks real but only exists under `LOCAL_MODE=true`.
- **Model download** (embeddings) runs on first search query; budget a
  few seconds for the first search to populate results.
- **Bun watch** reloads when any file under `services/backend/src`
  changes. If a test suddenly returns stale behaviour, force-touch
  `src/server.ts` or restart `./scripts/local/start.sh`.

---

## 9. Reuse as an agent brief

To hand this to a sub-agent:

> Read `dogfood.md`. Run every numbered test against
> `http://localhost:3000` (proxied to the backend on `:8080`). Record
> any test that returns a status code the doc does not predict, and
> any 5xx anywhere. Report the failures grouped by section, with
> (method, URL, observed status, body excerpt). Do not fix — just
> report.

To turn it into a regression suite later, port §1–§4 into
`services/backend/tests/integration/` (the scaffold there already has
Hono test helpers). §6–§8 stay here as operator docs.

# Backend (@localpulse/backend)

Hono-on-Bun TypeScript backend. Serves `/api/*`, `/mcp`, `/api/v1/*` and the
SEO/static SPA routes inside the single `frontend` Railway service. Also runs
`PublishService` synchronously and applies startup migrations on boot.

## Layout

```
src/
  app/              # createApp() — middleware stack, no domain routes
  config/           # env.ts, secrets.ts, constants.ts
  db/               # postgres.js pool, pgvector helpers
  migrations/       # runner.ts + splitter.ts (advisory-lock key 6_468_196_066_741_523_721)
  auth/             # Hanko JWT + CLI-token verifiers, bypass, identity map
  middleware/       # auth, validate (422 error envelope), security, gzip, trailing-slash
  observability/    # Sentry init + provider selector + perf helpers
  shared/           # SSRF, safe fetch, small shared utilities
  routes/           # (empty) — domain WPs fill
  storage/          # sync + async R2 interface stubs (WP-07/08/10 fill)
  server.ts         # entrypoint
scripts/
  dev.ts            # local run
  migrate.ts        # standalone migration runner (CI hook)
tests/
  unit/             # splitter, ssrf, auth-parser, validate-envelope, health
  integration/      # migrations against ephemeral Postgres
```

## Canonical commands

- Install: `bun install`
- Typecheck: `bun run typecheck`
- Tests: `bun test`
- Dev server: `bun run dev`
- Migrate: `bun run migrate`

## Contracts

All request/response shapes are validated with Zod schemas from
`@localpulse/api-contracts` (workspace package). When a domain WP adds a new
request body, put the schema in `libs/api-contracts/src/` first, then consume
it here via `validateBody(SchemaName)`.

## Dedupe

- `services/publish/same-start.ts` runs first: same title + venue + start is a
  duplicate even when ticket links differ, also when one title only adds words. It compares every date of both
  events, so one night of a run matches the run. The 409 lists the submitted
  starts already live (`live_starts`); others can be published alone. Reworded titles only produce
  `possible_duplicates` on the publish result; they never block.
- `services/publish/dedupe.ts` then scores looser matches within the date window.
- `scripts/dedupe-report.ts <city-feed.json>...` lists likely duplicates already
  published, by the same rules. It deletes nothing.

## Edge cache

- `middleware/edge-cache.ts` is the only place that sets edge lifetimes and
  `Cache-Tag`. Routes set `Cache-Control` for browsers; `no-store` opts out.
- `services/edge-cache/purge.ts` drops tags: `page` after a deploy (from
  `server.ts`), `data` after `lp-write.ts publish | delete | purge`. It needs
  `CLOUDFLARE_ZONE_ID` + `CLOUDFLARE_PURGE_TOKEN`; without them lifetimes are minutes.
- Never put a current timestamp or random value in a GET URL: each one is a miss.
- `GET /mcp` must stay 405. A 200 makes every open MCP client reconnect in a loop.

## Migration runner

- Reads `.sql` files from `platform/database/postgres/migrations/` (glob +
  filename order).
- Acquires Postgres advisory lock `6468196066741523721n` (BigInt).
- Ensures `public.schema_migrations(filename, checksum, applied_by,
  applied_at)` exists.
- Skips files whose checksum already matches; errors on checksum mismatch.
- Inserts new rows with `applied_by = 'backend'`.

## Auth

- `lp_cli_*` / `lp_mcp_*` tokens → `auth/cli-token.ts` (SHA-256 secret +
  `mcp_api_tokens` lookup).
- Everything else → Hanko JWT via `jose.createRemoteJWKSet` with JWKS cache.
- `LOCAL_MODE=true` + `AUTH_BYPASS=true` → dev user.
- Middleware attaches `c.set('user', { email, internalUserId, source })`.

## Validation

`middleware/validate.ts` converts Zod issues into a 422 envelope:
`{ detail: [{ loc, msg, type, input? }] }`.

## Error message discipline

Every 4xx/5xx error message the backend emits is consumed verbatim by
the `localpulse` CLI as the failure-envelope `message` field — agents
read it to decide their `next_action`. Discipline is non-negotiable:

1. **Name the specific failure.** No `"Failed to <verb>"` placeholders;
   no `"Internal server error"` filler. Identify the stage that failed
   (`dedupe`, `validation`, `media-store`, `embed-probe`) and the
   proximate cause.
2. **Name the resource state.** Identify what the resource is (id, URL,
   field name) so the consumer can act. e.g. `"Poster ${id} is in
   state \`compiled\`"`, `"This event matches existing event ${url}"`.
3. **Inline IDs and URLs.** When the throw site has a `draft_id`,
   `poster_id`, or `event_url`, include it verbatim in the message.
4. **No consumer-specific recovery prose.** Backend messages must NOT
   mention `localpulse <cmd>` or `LP_TOKEN` — recovery is the consumer's
   job (CLI: `packages/lp-cli/src/lib/emit/remedies.ts`; SPA / MCP:
   their own per-code mapping). Backend messages stop at "what failed
   and why."
5. **Don't scream — explain.** 5xx messages name the operation and the
   failing dependency or constraint (DB write, R2 PUT, upstream API)
   plus a retry hint. Internal-leaky details (file paths, stack
   frames, table+column names with PII) stay on the server side.

Forbidden phrases (drift test enforces — both at the start of a message
and anywhere as a CLI invocation):

| Pattern | Example | Why forbidden |
|---|---|---|
| `^Failed to ` | `"Failed to publish draft"` | Doesn't name cause or stage. |
| `^Internal server error` | `"Internal server error"` | Doesn't name dependency. |
| `^Not authenticated` | `"Not authenticated"` | Doesn't name what failed. |
| `localpulse <verb>` | `"Run \`localpulse drafts list --json\`"` | Consumer-specific recovery. |
| `LP_TOKEN` | `"set LP_TOKEN=..."` | Consumer-specific recovery. |

Use the canonical cause-only strings in `shared/error-messages.ts`
(`AuthErrorMessages.*`) for auth failures, or write a per-throw-site
message that names the failure + state. The CLI maps backend `code`
to recovery prose in `packages/lp-cli/src/lib/emit/remedies.ts`; SPA
toasts and MCP errors do their own equivalent.

`code` taxonomy (sourced from `BACKEND_ERROR_CODES` in
`@localpulse/api-contracts/error/codes` — drift test imports the same
const, so allowlist ↔ taxonomy stays in sync by construction):

| `code` | HTTP | Where | Meaning |
|---|---|---|---|
| `authorization_pending` | 400 | `auth-device.ts` | RFC 8628: device pairing not yet approved; keep polling. |
| `slow_down` | 400 | `auth-device.ts` | RFC 8628: poll interval too short; back off. |
| `access_denied` | 400 | `auth-device.ts` | RFC 8628: operator denied the pairing. |
| `expired_token` | 400 | `auth-device.ts` / `device-code.ts` | RFC 8628: pairing window expired. |
| `auth_header_missing` | 401 | `middleware/auth/resolve.ts` | No Authorization header on the request. |
| `auth_header_malformed` | 401 | `middleware/auth/resolve.ts` | Authorization header is not a `Bearer <token>`. |
| `auth_token_invalid` | 401 | middleware + ~30 defensive `NOT_AUTHENTICATED` sites | Token rejected (expired, revoked, wrong issuer) — also covers post-middleware defensive throws. |
| `auth_token_incomplete` | 401 | (planned) | Token has no email claim. |
| `auth_user_deleted` | 401 | `middleware/auth/resolve.ts` | CLI token references a deleted user. |
| `auth_infrastructure_failed` | 500 | `middleware/auth/resolve.ts` | JWKS fetch / CLI-token store unreachable. |
| `auth_jwt_required` | 401 | `middleware/auth/resolve.ts` | Endpoint mints CLI tokens; CLI-token auth refused. |
| `account_not_found_for_pairing` | 401 | `services/cli/tokens.ts` | Pre-pairing user lookup failed. |
| `cli_token_quota_full` | 409 | `services/cli/tokens.ts` | Account at `maxActiveTokensPerUser`. |
| `poster_owner_mismatch` | 403 | `services/edit/ownership.ts` + `routes/edit/*` + `cli/events-editable.ts` | Caller doesn't own the poster. |
| `poster_not_editable_state` | 409 | `routes/edit/event-patch.ts`, `delete.ts`, `cli/events.ts` | Poster is in `pending_enrichment` etc. — not in `compiled`/`enriched`. |
| `poster_not_found` | 404 | `routes/edit/{delete,ownership}.ts`, `routes/cli/events*.ts`, `routes/posters.ts` | poster_id 404. |
| `event_not_found` | 404 | `routes/events.ts` | Event slug / detail 404. |
| `media_not_found` | 404 | `routes/edit/media.ts` | poster_media row 404. |
| `entity_not_found` | 404 | `routes/edit/entities.ts` | Entity row 404. |
| `draft_not_found` | 404 | drafts CRUD / media / publish / lifecycle | Draft UUID not found. Carries `details: { draft_id }`. |
| `draft_media_not_found` | 404 | drafts media | Draft media id not found. Carries `details: { draft_id, media_id? }`. |
| `duplicate_event` | 409 | publish / lifecycle | Strong dedupe match. Carries `details: { poster_id, event_url?, live_starts? }`. |
| `invalid_event_data` | 422 | publish service | Draft `event_data` failed schema, was not JSON, or was missing. Carries `details.errors[]`. |
| `missing_draft_media` | 422 | publish service | Draft has no media or primary media has no `storage_path`. |
| `publish_error` | 500 | publish service | Generic publish-pipeline failure (race, search-blob, etc.). |

Adding a new `code` requires three updates in the same commit:
1. Append to `BACKEND_ERROR_CODES` in `libs/api-contracts/src/error/codes.ts`.
2. Add a row in this taxonomy table.
3. Add a remedy entry in `packages/lp-cli/src/lib/emit/remedies.ts`.

Drift tests on both sides enforce the trio:
- Backend: `services/backend/src/shared/error-responses.drift.test.ts`
  fails if a `codedError` / `structuredError` site uses a code not in
  `BACKEND_ERROR_CODES`.
- CLI: `packages/lp-cli/src/lib/emit/remedies.test.ts` fails if a code
  in `BACKEND_ERROR_CODES` has no remedy entry.

`structuredError(code, details, message?)` carries an optional
`message` alongside the machine `code`. Populate it for any structured
error whose `code` alone is not action-bearing — the CLI's
`extractApiErrorMessage` reads `detail.message` first, then
`detail.code`. RFC 8628 codes (whose taxonomy is the recovery) can
omit the message; everything else should set it.

Worked example — placeholder vs. cause-only message + code:

```ts
// ❌ "scream" — drift test rejects (placeholder phrase).
return c.json(simpleError("Failed to publish draft"), 500);

// ❌ also rejected — names a CLI command in the message.
return c.json(
  simpleError(
    `Publish pipeline failed for draft ${draftId}. Run \`localpulse drafts lint\`...`,
  ),
  500,
);

// ✅ cause + state, no consumer-specific recovery prose. Code lets the
//    CLI's `emit/remedies.ts` (or the SPA / MCP equivalents) supply
//    the recovery.
return c.json(
  codedError(
    `Publish pipeline failed unexpectedly for draft ${draftId} (see server logs). Retry safe in 30s.`,
    "publish_error",
  ),
  500,
);
```

Drift test: `shared/error-responses.drift.test.ts` (placeholder
phrases + code allowlist + hand-rolled-literal lint, scans
`routes/**`, `middleware/**`, `services/**`, `shared/**`).
Parse smoke: `shared/error-responses.parse.test.ts` (helpers produce
envelope-schema-valid bodies).

## SSRF

`shared/ssrf.ts` + `shared/fetch.ts`: DNS-resolve + block RFC1918, link-local,
cloud metadata, CGNAT, IPv6 loopback/ULA/link-local. `safeFetch()` follows up
to 3 redirects manually, re-validating each hop.

## Guardrails

- Per-module LOC budget: ≤500.
- No domain route code lives here yet — `src/routes/` stays empty.
- Do not change the advisory lock key or `schema_migrations` table shape.
- `/health` body is a public contract — do not change the shape.

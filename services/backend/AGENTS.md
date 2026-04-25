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
2. **Name the next action.** Every 4xx ends with the recovery: a CLI
   command (`localpulse auth login --device`), a route to call
   (`PATCH /api/drafts/:id` with the fixed JSON), or a settable
   constraint (file size, field shape).
3. **Inline IDs and URLs.** When the throw site has a `draft_id`,
   `poster_id`, or `event_url`, include it verbatim in the message —
   the agent grabs it with a regex.
4. **Don't scream — explain.** 5xx messages name the operation and the
   failing dependency or constraint (DB write, R2 PUT, upstream API)
   plus a retry hint. Internal-leaky details (file paths, stack
   frames, table+column names with PII) stay on the server side.

Forbidden phrases (drift test enforces): `"Failed to "`, `"Internal
server error"`, `"Not authenticated"`, `"Authentication unavailable"`,
`"Missing Authorization header"`, `"Invalid Authorization header
format"`, `"Invalid or expired token"`. Use the canonical
action-bearing strings in `shared/error-messages.ts`
(`AuthErrorMessages.*`) or write a per-throw-site message that names
the failure + recovery. Auth strings live in `error-messages.ts` so
every route surfaces the same recovery prose.

`code` taxonomy (drift test enforces — every value here MUST also be
in `CODE_ALLOWLIST` in `shared/error-responses.drift.test.ts`):

| `code` | Where | Meaning |
|---|---|---|
| `authorization_pending` | `auth-device.ts` | RFC 8628: device pairing not yet approved; keep polling. |
| `slow_down` | `auth-device.ts` | RFC 8628: poll interval too short; back off. |
| `access_denied` | `auth-device.ts` | RFC 8628: operator denied the pairing. |
| `expired_token` | `auth-device.ts` | RFC 8628: pairing window expired; start a new pairing. |
| `draft_not_found` | drafts CRUD / media / publish / lifecycle | Draft UUID not found (deleted, never minted, or wrong account). Carries `details: { draft_id }`. |
| `draft_media_not_found` | drafts media | Draft media id not found on this draft. Carries `details: { draft_id, media_id? }`. |
| `duplicate_event` | publish / lifecycle | Strong dedupe match: this event collides with an existing one. Carries `details: { poster_id, event_url? }`. |
| `invalid_event_data` | publish service | Draft `event_data` failed schema validation, was not JSON, or was missing. Carries `details.errors[]` with the Zod issues. |
| `missing_draft_media` | publish service | Draft has no media attached, or primary media has no `storage_path`. |
| `publish_error` | publish service | Generic publish-pipeline failure (insert/upsert race, search-blob failure). |

Adding a new `code`: update **both** the row above AND `CODE_ALLOWLIST`
in `services/backend/src/shared/error-responses.drift.test.ts` in the
same commit. CI gate: the drift test fails when either drifts.

`structuredError(code, details, message?)` carries an optional
`message` alongside the machine `code`. Populate it for any structured
error whose `code` alone is not action-bearing — the CLI's
`extractApiErrorMessage` reads `detail.message` first, then
`detail.code`. RFC 8628 codes (whose taxonomy is the recovery) can
omit the message; everything else should set it.

Worked example — placeholder vs. rewritten:

```ts
// ❌ "scream" — drift test rejects.
return c.json(simpleError("Failed to publish draft"), 500);

// ✅ specific failure + retry hint + which stage.
return c.json(
  simpleError(
    `Publish pipeline failed unexpectedly for draft ${draftId} (see ` +
    `server logs). Retry safe in 30s; if the same draft keeps failing, ` +
    `run \`localpulse drafts lint <event.json>\` to recheck the payload.`,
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

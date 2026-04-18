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

## SSRF

`shared/ssrf.ts` + `shared/fetch.ts`: DNS-resolve + block RFC1918, link-local,
cloud metadata, CGNAT, IPv6 loopback/ULA/link-local. `safeFetch()` follows up
to 3 redirects manually, re-validating each hop.

## Guardrails

- Per-module LOC budget: ≤500.
- No domain route code lives here yet — `src/routes/` stays empty.
- Do not change the advisory lock key or `schema_migrations` table shape.
- `/health` body is a public contract — do not change the shape.

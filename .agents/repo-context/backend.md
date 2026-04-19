---
owner: backend
last_verified: 2026-04-18
---

# Backend Context

The backend is a single Hono-on-Bun service in `services/backend/`. It serves
`/api/*`, `/mcp`, `/api/v1/*`, and the SEO/static SPA routes out of the same
process, and applies startup migrations against the shared Postgres. The
legacy Python runtime and its ingestion/enrichment/copywriter pipelines were
deleted in WP-14; publishing now runs synchronously inside the request
handler via `PublishService`.

## Layout

- `src/app/`            — `createApp()` middleware stack.
- `src/routes/`         — domain routes (events, drafts, edit, mcp, seo, v1, users, venues, …).
- `src/services/`       — publish, read, edit, drafts, mcp, seo, users.
- `src/db/`             — postgres.js pool, pgvector helpers, query modules.
- `src/migrations/`     — runner + splitter; advisory-lock coordinated.
- `src/auth/`           — Hanko JWT + CLI-token verifiers, LOCAL_MODE bypass.
- `src/middleware/`     — auth, validate (422 envelope), security, gzip, trailing-slash.
- `src/observability/`  — Sentry init + provider selector + perf helpers.
- `src/shared/`         — SSRF, safe fetch, small shared utilities.
- `src/clients/`        — Google Places client.
- `src/storage/`        — R2 / MinIO interfaces.

## Publish path

1. Validate canonical draft JSON (Zod, from `@localpulse/api-contracts`).
2. Metadata-first dedupe via `StructuredDedupeService`.
3. Insert event + poster + poster_media rows, plus `search_blob`.
4. Return the public event URL.

No vision, copywriter, scraper, entity-enrichment, or ABSURD code lives in
this service. Do not reintroduce them.

## Safety and consistency notes

- Keep schema changes synchronized with `platform/database/postgres/migrations/`.
- Do not reintroduce a separate enrichment worker or queue service — the
  single `frontend` Railway container is the entire runtime.
- Entity vocabulary (`entity_type`, `event_role`) is free-form. No allowlists.

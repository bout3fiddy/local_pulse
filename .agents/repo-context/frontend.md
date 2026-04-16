---
owner: frontend
last_verified: 2026-02-19
---

# Frontend Context

## Architecture

- Frontend combines a FastAPI JSON/API+SEO surface with a SolidJS SPA in `services/public-runtime`.
- Primary search API is `POST /api/events/search` using hybrid FTS + trigram query logic.
- Event SEO/canonical handling is in `services/public-runtime/api/seo_routes.py` and services under `services/public-runtime/services/seo_*`.

## High-signal guardrails

- Keep canonical event URL behavior aligned between backend builders and frontend slug helpers.
- Preserve JSON-LD escaping in SEO HTML responses.
- `/dev` is the canonical MCP onboarding page and uses SolidUI wrappers; avoid introducing direct Kobalte dialog usage outside allowed wrappers.
- `/dev` click-state handlers that can cause scroll jumps should use the existing no-jump helper pattern in `pages/devdocs/DevDocs.tsx` (shared via `useAdvancedSettings`).
- For modal behavior, avoid `forceMount` on Kobalte dialogs unless close/unmount behavior is guaranteed.

## Frontend tests and checks

- Unit/integration: `cd services/public-runtime && bun run test:coverage`
- Visual checks: `bunx playwright test tests/visual/<spec>.ts`
- If local dev appears stale, clear/unregister SW cache paths before assuming build issues.

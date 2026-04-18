---
owner: frontend
last_verified: 2026-04-18
---

# Frontend Context

## Architecture

- SolidJS SPA lives in `services/public-runtime/`. The unified JSON API, MCP, and SEO endpoints are served by the Hono-on-Bun backend in `services/backend/` inside the same Railway container.
- Primary search API is `POST /api/events/search` using hybrid FTS + trigram query logic.
- Event SEO/canonical rendering lives in `services/backend/src/routes/seo/` + `services/backend/src/services/seo/`.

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

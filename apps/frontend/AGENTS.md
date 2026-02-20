# Frontend Agent Notes

Use this file for work in `apps/frontend`.

## Focus areas

- SPA UX/search flows, FastAPI frontend API routes, SEO/canonical rendering, and `/mcp-api` onboarding UX.

## Guardrails

- Keep event canonical URL behavior consistent between backend SEO builders and frontend slug utilities.
- Preserve JSON-LD escaping behavior in SEO HTML generation.
- Reuse existing SolidUI/Kobalte wrapper components (`ModalShell`, `BaseModal`, etc.) instead of direct raw dialog primitives.
- For `/mcp-api`, keep flat visual overrides and interaction behavior scoped to existing page-specific style selectors.
- Use `runWithoutScrollJump` patterns for click-driven state transitions on `/mcp-api` where browser scroll resets are known.

## Commands

- `cd apps/frontend && bun run test:coverage`
- `cd apps/frontend && bun run lint`

## Deep links

- `../../.agents/repo-context/frontend.md`
- `../../.agents/repo-context/index.md`

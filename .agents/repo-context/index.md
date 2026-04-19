---
owner: platform
last_verified: 2026-04-18
---

# Local Pulse Deep Context Index

Use this directory for detailed, domain-heavy, or volatile repo guidance that should not live in root `AGENTS.md`.

## Domain guides

- Frontend and SEO runtime details: `.agents/repo-context/frontend.md`
- Infrastructure, release, and deploy notes: `.agents/repo-context/infra.md`
- Backend (TS Hono + Bun) layout and publish path: `.agents/repo-context/backend.md`
- Observability is intentionally separated from repo context. Start at `.agents/observability/index.md`.

## Scoped instruction files

- Frontend scope: `services/public-runtime/AGENTS.md`
- Backend scope: `services/backend/AGENTS.md`
- CLI scope: `packages/lp-cli/AGENTS.md`
- Infra scope: `platform/infra/AGENTS.md`

Whenever a new `AGENTS.md` is added under repo scope, add a sibling `CLAUDE.md` file containing exactly `@AGENTS.md`.

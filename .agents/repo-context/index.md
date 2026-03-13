---
owner: platform
last_verified: 2026-02-19
---

# Local Pulse Deep Context Index

Use this directory for detailed, domain-heavy, or volatile repo guidance that should not live in root `AGENTS.md`.

## Domain guides

- Frontend and SEO runtime details: `.agents/repo-context/frontend.md`
- Infrastructure, release, and deploy notes: `.agents/repo-context/infra.md`
- Backend static pipeline map and service boundaries: `.agents/repo-context/backend.md`
- Agentic ingest/runtime/extension details: `.agents/repo-context/agent.md`
- Observability is intentionally separated from repo context. Start at `.agents/observability/index.md`.

## Scoped instruction files

- Frontend scope: `services/public-runtime/AGENTS.md`
- Agent scope: `apps/agent/AGENTS.md`
- Infra scope: `platform/infra/AGENTS.md`

Whenever a new `AGENTS.md` is added under repo scope, add a sibling `CLAUDE.md` file containing exactly `@AGENTS.md`.

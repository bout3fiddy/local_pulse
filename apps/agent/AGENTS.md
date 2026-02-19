# Agent Service Notes

Use this file for work in `apps/agent`.

## Focus areas

- Agentic ingest API, runtime orchestration, extension integration, and run-artifact/debug flows.

## Guardrails

- Keep prepare/apply boundaries explicit; avoid reintroducing hidden side effects in prepare paths.
- Maintain deterministic apply writes and transaction-safe behavior.
- Keep `/api/agentic/*` BYOAH-safe: no server-side web scraping/model scrape calls; caller-supplied research artifacts are required.
- Do not break CLI JSON outputs consumed by runtime tool adapters.
- Keep auth, rate limits, and URL validation protections intact.
- Preserve general-purpose extraction behavior; avoid event/location-specific hardcoding.

## Commands

- `uv run pytest tests/agent`
- `cd apps/agent/runtime && bun run build`

## Deep links

- `../../.agents/repo-context/agent.md`
- `../../.agents/repo-context/index.md`

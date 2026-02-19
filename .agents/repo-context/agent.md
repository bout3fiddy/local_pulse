---
owner: agent-platform
last_verified: 2026-02-19
---

# Agentic Ingest Context

## Scope

- Agent service lives in `apps/agent`.
- FastAPI entrypoint: `apps/agent/main.py`.
- Core routes: `/api/agentic/ingest`, `/api/agentic/prepare`, `/api/agentic/apply`.

## Current flow

- Agentic ingest path is Prepare -> (optional review) -> Apply.
- Pi runtime/toolchain is responsible for Stage 0 input assembly and related run artifacts.
- Run artifacts are persisted under `.agentic_runs/<run_id>/` for trace/debug workflows.

## Implementation guardrails

- Keep deterministic apply behavior explicit and transactional.
- Avoid noisy stdout in Python CLI tools used by runtime tool adapters that parse JSON.
- Preserve URL safety validation and auth/rate-limiting behavior across ingest endpoints.
- Extension and agent API defaults may differ for local vs production; keep environment mapping explicit.

## Useful commands

- Python tests (agent subset): `uv run pytest tests/agent`
- Runtime build: `cd apps/agent/runtime && bun run build`

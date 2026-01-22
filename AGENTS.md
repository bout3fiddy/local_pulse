# Agent Notes for Local Pulse

## Repo overview
- Local Pulse is an event poster ingestion/analysis platform; core services live in `apps/ingestion`, `apps/model_service`, `apps/enrichment`, and the user-facing app in `apps/frontend`.

## Devcontainer networking
- Inside the devcontainer, `localhost` refers to the container, not the host machine.
- To access host services (e.g., dev servers running on the host), use `host.docker.internal` instead of `localhost`.
- Example: `http://host.docker.internal:3100` for the admin frontend, `http://host.docker.internal:8002` for the admin API.
- Vite configs have `allowedHosts: ['host.docker.internal']` to permit browser access from within the container.

## Git hooks
- pre-commit is no longer used in this repo. Use `prek` with the existing `.pre-commit-config.yaml`.
- Install hooks with `uv run prek install -f` (especially if pre-commit hooks were installed previously).
- Run hooks with `uv run prek run --all-files` or `uv run prek run --files <paths>`.
- If `uv run` cannot write `.venv-container` due to permissions, set `UV_PROJECT_ENVIRONMENT=.venv`.

## Python tooling
- The repo pins Python 3.12 via `.python-version` so `uv run` defaults to 3.12.
- Deploy Dockerfiles and deploy scripts currently target Python 3.11 base images (including `base:python-3.11` and model_service), and `scripts/local/start.sh` only probes python3.12/3.11/3.10.

## Frontend tests
- Frontend app lives in `apps/frontend`; run Vitest via `cd apps/frontend && bun run test:coverage`.

## Admin analytics deploy
- Admin analytics Cloud Run deploy is via `deploy/admin_analytics.sh` (preflight: `./deploy/preflight.sh --admin-analytics`) and requires Secret Manager entries plus Sentry/GA4/Billing env vars.

## Docs
- `docs/` is gitignored; new files under `docs/specs/` won't appear in git status unless unignored.

## Frontend analytics + CSP
- Frontend CSP is set in `apps/frontend/main.py`; allowlisting new external scripts (e.g., GA4 `googletagmanager.com`) or beacons (e.g., `google-analytics.com`) must be added to `script-src`/`connect-src`.
- GA4 measurement ID is hardcoded in `apps/frontend/src/lib/ga4.ts` (`GA_TAG_ID`), not env-configurable.

## Agentic gateway (admin-only)
- `apps/agentic_gateway/` contains a self-contained agentic ingestion path; entrypoint is `python -m apps.agentic_gateway.cli` (create-poster/apply/validate-pulse/scrape-url/moondream-extract/get-bundle).
- Local runner lives in `apps/agentic_gateway/agent` and runs `npm run ingest -- <poster.jpg>` with outputs under `.agentic_runs/<poster_id>`.

## Admin analytics auth
- Admin analytics frontend auth state is managed in `apps/admin_platform/src/stores/adminAuth.ts` and pulls config from `/api/auth/config`.
- Takopi integration notes live in `apps/agentic_gateway/takopi.md`; `/ingest` command definition is in `apps/agentic_gateway/claude_commands/ingest.md` (symlink into `.claude/commands/`).

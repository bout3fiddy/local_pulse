# Agent Notes for Local Pulse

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

## Frontend tests
- Frontend app lives in `apps/frontend`; run Vitest via `cd apps/frontend && bun run test:coverage`.

## Admin analytics deploy
- Admin analytics Cloud Run deploy is via `deploy/admin_analytics.sh` (preflight: `./deploy/preflight.sh --admin-analytics`) and requires Secret Manager entries plus Sentry/GA4/Billing env vars.

## Docs
- `docs/` is gitignored; new files under `docs/specs/` won't appear in git status unless unignored.

## Frontend analytics + CSP
- Frontend CSP is set in `apps/frontend/main.py`; allowlisting new external scripts (e.g., GA4 `googletagmanager.com`) or beacons (e.g., `google-analytics.com`) must be added to `script-src`/`connect-src`.
- GA4 measurement ID is hardcoded in `apps/frontend/src/lib/ga4.ts` (`GA_TAG_ID`), not env-configurable.

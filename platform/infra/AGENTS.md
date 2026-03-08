# Infrastructure Agent Notes

Use this file for work in `platform/infra`.

## Focus areas

- Dockerfiles, Railway deployment configuration, Railway CLI runbooks, and environment-specific runtime config.

## Railway topology (production)

- **frontend** — public web service, `Dockerfile.frontend`, port 8080. Serves the SolidJS SPA and unified API (ingestion, MCP, public runtime).
- **enrichment-worker** — private service, `Dockerfile.enrichment`, port 8080. HTTP API triggered by Postgres job queue or direct calls.
- **queue-worker** — private service, `Dockerfile.enrichment` (same image), no port. Runs the Postgres-backed poll loop and is the only service that applies startup migrations.
- Shared config-as-code defaults: `railway.toml` at repo root.
- Per-service overrides (dockerfilePath, watch patterns, start commands, domains, HTTP health checks) are managed with `railway environment edit --service-config ...`.
- Read back live Railway state with `railway environment config --json`.

## Guardrails

- Production runs on Railway. GCP/Terraform infrastructure has been removed.
- Dockerfiles live in `platform/infra/deploy/dockerfiles/`.
- Deploy from the repo root with Railway CLI. The canonical rollout order is `queue-worker`, then `enrichment-worker`, then `frontend`.
- `frontend` and `enrichment-worker` must only verify schema state on startup; they do not run DDL.
- Environment variables and secrets are managed with `railway variable ...`; the dashboard is fallback inspection tooling, not the canonical deploy path.

## Deep links

- `../.agents/repo-context/infra.md`
- `../.agents/repo-context/index.md`

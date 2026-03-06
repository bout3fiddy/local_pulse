# Infrastructure Agent Notes

Use this file for work in `platform/infra`.

## Focus areas

- Dockerfiles, Railway deployment configuration, and environment-specific runtime config.

## Railway topology (production)

- **frontend** — public web service, `Dockerfile.frontend`, port 8080. Serves the SolidJS SPA and unified API (ingestion, MCP, public runtime).
- **enrichment-worker** — private service, `Dockerfile.enrichment`, port 8080. HTTP API triggered by Postgres job queue or direct calls.
- **queue-worker** — private service, `Dockerfile.enrichment` (same image), no port. Runs the Postgres-backed poll loop for enrichment jobs.
- Shared config-as-code defaults: `railway.toml` at repo root.
- Per-service overrides (dockerfilePath, env vars, domains) are configured in the Railway dashboard.

## Guardrails

- Production runs on Railway. GCP/Terraform infrastructure has been removed.
- Dockerfiles live in `platform/infra/deploy/dockerfiles/`.
- Environment variables and secrets are managed via the Railway dashboard.

## Deep links

- `../.agents/repo-context/infra.md`
- `../.agents/repo-context/index.md`

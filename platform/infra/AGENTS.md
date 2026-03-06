# Infrastructure Agent Notes

Use this file for work in `platform/infra`.

## Focus areas

- Railway service configuration, deploy scripts, release orchestration, and environment-specific runtime config.
- Legacy Terraform stacks/modules remain until WP-13 cleanup.

## Railway topology (production)

- **frontend** — public web service, `Dockerfile.frontend`, port 8080. Serves the SolidJS SPA and unified API (ingestion, MCP, public runtime).
- **enrichment-worker** — private service, `Dockerfile.enrichment`, port 8080. HTTP API triggered by Postgres job queue or direct calls.
- **queue-worker** — private service, `Dockerfile.enrichment` (same image), no port. Runs the Postgres-backed poll loop for enrichment jobs.
- Shared config-as-code defaults: `railway.toml` at repo root.
- Per-service overrides (dockerfilePath, env vars, domains) are configured in the Railway dashboard.

## Guardrails

- Use repository scripts (`tf.sh`, `release.sh`, deploy scripts) before ad-hoc cloud commands.
- Keep staging/prod environment resolution explicit to prevent cross-environment operations.
- Preserve release safety rails.
- For Python infra scripts, only keep `from __future__ import annotations` when runtime-safe typing depends on postponed evaluation (for example unquoted forward references or `TYPE_CHECKING`-only type imports).

## Commands

- `./platform/infra/scripts/tf.sh <prod|staging> init|plan|apply`
- `./platform/infra/scripts/release.sh staging`
- `./platform/infra/scripts/release.sh promote`
- `./platform/infra/scripts/release.sh suspend-staging`

## Deep links

- `../.agents/repo-context/infra.md`
- `../.agents/repo-context/index.md`

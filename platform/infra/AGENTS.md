# Infrastructure Agent Notes

Use this file for work in `platform/infra`.

## Focus areas

- Dockerfiles, Railway deployment configuration, Railway CLI runbooks, and environment-specific runtime config.

## Railway topology (production)

- **frontend** — public web service, `Dockerfile.frontend`, port 8080. Serves the SolidJS SPA and unified API (ingestion, MCP, public runtime).
- **queue-worker** — private service, `Dockerfile.enrichment`, no port. Runs the Absurd workflow worker and is the only service that applies startup migrations.
- **Postgres-DMF1** — production database.
- **pg-backup** — nightly pg_dump to R2.

Shared config-as-code defaults: `railway.toml` at repo root.
Per-service overrides are managed with `railway environment edit --service-config ...` and read back via `railway environment config --json`.

## Guardrails

- Production runs on Railway. GCP/Terraform infrastructure has been removed.
- Dockerfiles live in `platform/infra/deploy/dockerfiles/`.
- The canonical rollout order is always `queue-worker` then `frontend`, because `queue-worker` owns startup migrations.
- `frontend` must only verify schema state on startup; it does not run DDL.
- Environment variables and secrets are managed with `railway variable ...`; the dashboard is fallback inspection tooling.
- GitHub runs CI, not auto-deploy. A merge to `main` does not trigger a release.

## Release workflow

Use `./platform/infra/scripts/deploy.sh` for all deployments.

```bash
./platform/infra/scripts/deploy.sh "what changed"
```

The script deploys queue-worker before frontend (correct order).

Before deploying:
- Run `git status --short` — if the tree is dirty and the user didn't ask to deploy local changes, stop and clarify.
- Any branch can be deployed; do not require merging to `main` first.

Validate after rollout:
- `railway service status --all`
- `railway logs --service <svc> --lines 200`
- `curl -fsS https://localpulse.nl/health`

Roll back: `railway redeploy --service <service> --yes`

## Deep links

- `../.agents/repo-context/infra.md`
- `../.agents/repo-context/index.md`

# Infrastructure Agent Notes

Use this file for work in `platform/infra`.

## Focus areas

- Dockerfiles, Railway deployment configuration, Railway CLI runbooks, and environment-specific runtime config.

## Railway topology (production)

- **frontend** — public web service, `Dockerfile.backend`, port 8080. Serves the SolidJS SPA and unified API (ingestion, MCP, public runtime) — now on Hono + Bun (TS port of the Python runtime). Also runs `PublishService` synchronously inside the request handler and applies startup migrations on boot. `Dockerfile.frontend` (Python/FastAPI) is retained only as a rollback target.
- **Postgres-DMF1** — production database.
- **pg-backup** — nightly pg_dump to R2.

Shared config-as-code defaults: `railway.toml` at repo root.
Per-service overrides are managed with `railway environment edit --service-config ...` and read back via `railway environment config --json`.

The legacy `queue-worker` / `enrichment-worker` service was decommissioned and deleted. Do not recreate it — publishing runs synchronously inside `frontend`.

## Guardrails

- Production runs on Railway. GCP/Terraform infrastructure has been removed.
- Dockerfiles live in `platform/infra/deploy/dockerfiles/`. The live image is `Dockerfile.backend` (and the small `pgbackup` image). `Dockerfile.frontend` remains as a retired rollback target; `Dockerfile.enrichment` was removed in Phase 5.
- The frontend container runs startup migrations on its own now that there is no separate worker; ensure new migrations are idempotent.
- Do not reintroduce a separate enrichment service. Synchronous publish is the design.
- Environment variables and secrets are managed with `railway variable ...`; the dashboard is fallback inspection tooling.
- GitHub runs CI, not auto-deploy. A merge to `main` does not trigger a release.

## Release workflow

Use `./platform/infra/scripts/deploy.sh` for all deployments.

```bash
./platform/infra/scripts/deploy.sh "what changed"
```

The script deploys the `frontend` service.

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

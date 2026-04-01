# Infrastructure Agent Notes

Use this file for work in `platform/infra`.

## Focus areas

- Dockerfiles, Railway deployment configuration, Railway CLI runbooks, and environment-specific runtime config.

## Railway topology (production)

- **frontend** — public web service, `Dockerfile.frontend`, port 8080. Serves the SolidJS SPA and unified API (ingestion, MCP, public runtime).
- **queue-worker** — private service, `Dockerfile.enrichment` (same image), no port. Runs the Absurd workflow worker and is the only service that applies startup migrations.
- The private `/enqueue` API code remains in `src/local_pulse/enrichment_worker/api.py`, but it is not a standalone Railway service in production.
- Shared config-as-code defaults: `railway.toml` at repo root.
- Per-service overrides (dockerfilePath, watch patterns, start commands, domains, HTTP health checks) are managed with `railway environment edit --service-config ...`.
- Read back live Railway state with `railway environment config --json`.

## Guardrails

- Production runs on Railway. GCP/Terraform infrastructure has been removed.
- Dockerfiles live in `platform/infra/deploy/dockerfiles/`.
- Deploy from the repo root with Railway CLI. The canonical rollout order is `queue-worker`, then `frontend`.
- `frontend` must only verify schema state on startup; it does not run DDL.
- Environment variables and secrets are managed with `railway variable ...`; the dashboard is fallback inspection tooling, not the canonical deploy path.
- GitHub runs CI, not repo-owned auto-deploy. A merge to `main` does not trigger an in-repo release workflow.

## Release latest changes workflow

Use this workflow when the user asks to release, deploy, or ship the latest changes.

1. Resolve the release source before touching Railway.
   - `railway up` deploys the current checkout, including uncommitted local changes.
   - Run `git status --short` first. If the tree is dirty and the user did not explicitly ask to deploy those local changes, stop and clarify.
   - Deploy from whichever branch the user is on. Any branch can be deployed to production — do not require or merge to `main` first.

2. Refresh the comparison base and Railway context.
   - `git fetch origin main`
   - `railway status --json`
   - Optional read-back before config-sensitive work: `railway environment config --json`

3. Detect which Railway services actually need a release.
   - Preferred command:
     `./platform/infra/scripts/detect_changed_services.sh --base-ref origin/main --railway-services`
   - This compares `HEAD` against the merge-base with `origin/main` and returns actual Railway services in safe rollout order.
   - Current output contract:
     - empty output: no Railway deploy required
     - `frontend`: only the public runtime changed
     - `queue-worker`: enrichment image or migration ownership changed
     - `queue-worker,frontend`: shared/runtime-wide change affecting both runtime surfaces

4. If you need the lower-level release buckets instead of direct service names, use:
   - `./platform/infra/scripts/detect_changed_services.sh --base-ref origin/main`
   - Map them as:
     - `base` -> deploy `queue-worker`, then `frontend`
     - `enrichment` -> deploy `queue-worker`
     - `frontend` -> deploy `frontend`

5. Deploy only the impacted services, preserving the returned order.
   - Single-service example:
     `railway up --service frontend --detach -m "release: <summary>"`
   - Multi-service example from the detector output:
     ```bash
     services="$(./platform/infra/scripts/detect_changed_services.sh --base-ref origin/main --railway-services)"
     for service in $(printf '%s' "${services}" | tr ',' ' '); do
       railway up --service "${service}" --detach -m "release: <summary>"
     done
     ```
   - Never deploy `frontend` before `queue-worker` when both are affected, because `queue-worker` owns startup migrations.

6. Validate the release after rollout.
   - `railway service status --all --json`
   - `railway logs --service queue-worker --lines 200 --json` when `queue-worker` was deployed
   - `railway logs --service frontend --lines 200 --json` when `frontend` was deployed
   - `curl -fsS https://localpulse.nl/health` when `frontend` was deployed

7. Roll back only the failing service.
   - `railway deployment list --service <service> --limit 10 --json`
   - `railway redeploy --service <service> --yes`

## Changed-service heuristics

- `services/public-runtime/*`, `src/local_pulse/public_runtime/*`, `src/local_pulse/ingestion/*`, `src/local_pulse/mcp/*`, and `libs/web/design-system/*` imply `frontend`.
- `services/enrichment-worker/*` and `src/local_pulse/enrichment_worker/*` imply `queue-worker`.
- `src/local_pulse/shared/*`, `src/local_pulse/pipeline/*`, `src/local_pulse/integrations/*`, `platform/database/postgres/migrations/*`, `railway.toml`, and `platform/infra/deploy/dockerfiles/Dockerfile.base` imply both runtime surfaces, so release `queue-worker` and `frontend`.
- `platform/infra/deploy/dockerfiles/Dockerfile.frontend` implies `frontend`.
- `platform/infra/deploy/dockerfiles/Dockerfile.enrichment` implies `queue-worker`.

## Scaling quick-reference

- Scale frontend replicas:
  `railway environment edit --service-config frontend deploy.numReplicas 2`
- Multi-region (Netherlands + US West):
  `railway environment edit --service-config frontend deploy.multiRegionConfig '{"europe-west4-drams3a":{"numReplicas":2},"us-west2":{"numReplicas":1}}'`
- Note: Railway replicas are always-on (no scale-to-zero). Prefer multi-worker Uvicorn and caching before adding replicas.

## Deep links

- `../.agents/repo-context/infra.md`
- `../.agents/repo-context/index.md`

# Infrastructure Agent Notes

Production runs on Railway behind Cloudflare. This file is the only runbook; other docs link here.

## Services

- **frontend**: the web app. `Dockerfile.backend`, port 8080, health check `/health`. Serves the SolidJS SPA, the read-only API, MCP and feeds, and applies migrations on boot. Migrations must be idempotent.
- **Postgres-DMF1**: production database.
- **pg-backup**: `pg_dump` to R2, `Dockerfile.pgbackup`, daily at 03:00 UTC. It shows as `STOPPED` between runs. Each run overwrites the same R2 key, so only the last backup exists.

Dockerfiles live in `deploy/dockerfiles/`. Do not add a queue or enrichment service.

## Deploying the web app

**Merging to `main` deploys to production.** Railway watches the repo and builds when a commit touches a path in `railway.toml#watchPatterns`. There is no CI: run the affected tests and `prek` before merging.

To deploy a branch without merging:

```bash
./platform/infra/scripts/deploy.sh "what changed"
```

- It uploads the working tree, uncommitted changes included. If `git status --short` is not empty and the user did not ask to deploy local changes, stop and ask.
- The next merge to `main` replaces it, so merge the branch or the change is lost.

Check the rollout:

```bash
railway deployment list --service frontend
railway logs --service frontend --lines 200
curl -fsS https://localpulse.nl/health
```

The app purges its pages from Cloudflare 20 and 120 seconds after boot; look for `[edge-cache] Purge after deploy: purged` in the logs.

## Rolling back

Revert the commit on `main` and merge, or use **Rollback** on an older deployment in the Railway dashboard. `railway redeploy` is not a rollback: it ships the latest deployment again.

## Config

- `railway.toml` overrides the service settings on Railway for every deploy, so change the Dockerfile, watch patterns and restart policy there. `railway environment edit` has no effect on those.
- Everything else (domain, health check, cron, variables) is set on Railway. Read it with `railway environment config --json`; that prints secret values, so filter out `variables`.
- `railway environment edit` waits on stdin in a non-interactive shell. Add `< /dev/null`.
- **pg-backup** has no repo connected, and `railway.toml` points at the web app. To redeploy it, temporarily set `dockerfilePath` to `Dockerfile.pgbackup` and `restartPolicyType` to `NEVER`, run `railway up --service pg-backup`, then restore the file. Never commit that change.

## Cloudflare

- The cache rule "Cache Public Feeds and API" makes public GETs on `localpulse.nl` cacheable. Lifetimes and purge tags come from the app: see `services/backend/AGENTS.md` § Edge cache.
- `CLOUDFLARE_ZONE_ID` and `CLOUDFLARE_PURGE_TOKEN` on `frontend` allow the purge. The token can only purge `localpulse.nl`.

# Local Pulse Infrastructure

Production hosting runs on Railway. Dockerfiles live in `platform/infra/deploy/dockerfiles/`.

## Runtime topology

- `frontend`: public runtime, ingestion APIs, MCP, `/health`. Applies startup migrations on boot and runs `PublishService` synchronously inside the request handler. Now built from `Dockerfile.backend` (Hono on Bun) — the retired `Dockerfile.frontend` (FastAPI) is kept only for rollback. `deploy.sh` pins `build.dockerfilePath` on every deploy.

## Deploying

```bash
./platform/infra/scripts/deploy.sh "what changed"
```

The script pins `build.dockerfilePath` to `Dockerfile.backend` before calling `railway up`.

## Other Railway operations

```bash
# Read live service config
railway environment config --json

# Update per-service config
railway environment edit --service-config frontend build.dockerfilePath platform/infra/deploy/dockerfiles/Dockerfile.backend

# Roll back a service
railway redeploy --service <service> --yes
```

Secrets stay out of the repo. Set them with `railway variable set ...` and inspect them with `railway variable list --json`.

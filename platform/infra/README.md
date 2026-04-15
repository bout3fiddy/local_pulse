# Local Pulse Infrastructure

Production hosting runs on Railway. Dockerfiles live in `platform/infra/deploy/dockerfiles/`.

## Runtime topology

- `frontend`: public runtime, ingestion APIs, MCP, `/health`. Applies startup migrations on boot and runs `PublishService` synchronously inside the request handler.

## Deploying

```bash
./platform/infra/scripts/deploy.sh "what changed"
```

## Other Railway operations

```bash
# Read live service config
railway environment config --json

# Update per-service config
railway environment edit --service-config frontend build.dockerfilePath platform/infra/deploy/dockerfiles/Dockerfile.frontend

# Roll back a service
railway redeploy --service <service> --yes
```

Secrets stay out of the repo. Set them with `railway variable set ...` and inspect them with `railway variable list --json`.

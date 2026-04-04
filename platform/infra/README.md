# Local Pulse Infrastructure

Production hosting runs on Railway. Dockerfiles live in `platform/infra/deploy/dockerfiles/`.

## Runtime topology

- `frontend`: public runtime, ingestion APIs, MCP, `/health`
- `queue-worker`: private background worker, `python -m local_pulse.enrichment_worker.queue_consumer`

`queue-worker` is the only service that runs startup migrations and the Absurd workflow worker. `frontend` only verifies that the database schema matches the repo head before serving traffic. The private `/enqueue` API code remains in `src/local_pulse/enrichment_worker/api.py`, but it is not part of the production Railway topology.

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
railway environment edit --service-config queue-worker build.dockerfilePath platform/infra/deploy/dockerfiles/Dockerfile.enrichment
railway environment edit --service-config queue-worker deploy.startCommand "python -m local_pulse.enrichment_worker.queue_consumer"

# Roll back a service
railway redeploy --service <service> --yes
```

Secrets stay out of the repo. Set them with `railway variable set ...` and inspect them with `railway variable list --json`.

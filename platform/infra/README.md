# Local Pulse Infrastructure

Production hosting runs on Railway. Dockerfiles live in `platform/infra/deploy/dockerfiles/`.

Runtime topology:
- `frontend`: public runtime, ingestion APIs, MCP, `/health`
- `enrichment-worker`: private HTTP service, `/health`
- `queue-worker`: private background worker, `python -m local_pulse.enrichment_worker.queue_consumer`

`queue-worker` is the only service that runs startup migrations. `frontend` and `enrichment-worker` only verify that the database schema matches the repo head before serving traffic.

Canonical Railway operations:

```bash
# Read live service config
railway environment config --json

# Update per-service config
railway environment edit --service-config frontend build.dockerfilePath platform/infra/deploy/dockerfiles/Dockerfile.frontend
railway environment edit --service-config enrichment-worker build.dockerfilePath platform/infra/deploy/dockerfiles/Dockerfile.enrichment
railway environment edit --service-config queue-worker deploy.startCommand "python -m local_pulse.enrichment_worker.queue_consumer"

# Roll out code in production order
railway up --service queue-worker --detach -m "<summary>"
railway up --service enrichment-worker --detach -m "<summary>"
railway up --service frontend --detach -m "<summary>"

# Roll back a service
railway deployment list --service <service> --limit 10 --json
railway redeploy --service <service> --yes
```

Secrets stay out of the repo. Set them with `railway variable set ...` and inspect them with `railway variable list --json`.

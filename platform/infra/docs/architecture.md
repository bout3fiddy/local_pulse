# Architecture

## Responsibility split

- OpenTofu (`platform/infra/`) reconciles platform shape:
  - Cloud Run services
  - service accounts + IAM
  - Secret Manager accessor grants
  - Pub/Sub topic + push subscription
  - HTTPS load balancer + path routing
  - domain mappings
- Runtime deploy logic (`platform/infra/deploy/`) handles build/push/revision rollout.

Deploy scripts must not mutate OpenTofu-owned topology.

## Layout

```text
platform/infra/
  modules/              # Reusable primitives
  stacks/local_pulse/   # App composition
  environments/
    prod/
    staging/
  deploy/
    scripts/            # Internal runtime deploy scripts
    dockerfiles/        # Image build definitions
    cloudbuild.yaml
  scripts/
    tf.sh               # OpenTofu wrapper
    release.sh          # Operator release entrypoint
    export_runtime_config.sh
    ensure_secret_aliases.sh
    detect_changed_services.sh
  docs/
```

## Service topology

- Public:
  - `frontend` (includes ingestion + MCP endpoints)
  - `admin-analytics` (optional)
- Internal:
  - `enrichment-worker`

## Routing

- HTTPS LB:
  - default -> `frontend`
  - `/ingestion/*` and `/mcp*` -> `frontend`
- Admin and MCP domain mappings are optional per environment settings.

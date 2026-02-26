# Local Pulse Infrastructure

Infrastructure and deployment for Local Pulse on Google Cloud.

## Operator entrypoints

Use only these commands directly:
- `./platform/infra/scripts/tf.sh <prod|staging> <init|plan|apply|output|...>`
- `./platform/infra/scripts/release.sh staging`
- `./platform/infra/scripts/release.sh promote`
- `./platform/infra/scripts/release.sh suspend-staging`
- `./platform/infra/scripts/export_runtime_config.sh --environment <prod|staging>`
- `./platform/infra/scripts/ensure_secret_aliases.sh ...`
- `./platform/infra/scripts/prune_artifact_registry.sh ...`

`platform/infra/deploy/scripts/` and `platform/infra/deploy/dockerfiles/` are internal implementation used by `release.sh`.

## Ownership model

- OpenTofu (`platform/infra/`) owns infrastructure topology:
  - service accounts + IAM
  - Pub/Sub topology
  - load balancer + domain mappings
  - Cloud Run service resources
- Deploy scripts own runtime rollout details:
  - image build/push
  - Cloud Run revision rollout and traffic controls

## Runtime topology

- `frontend` (includes frontend routes, ingestion APIs, MCP transport)
- `enrichment-worker`
- `admin-analytics` (optional)

## Quickstart

1. Copy env templates:
   - `platform/infra/environments/<env>/backend.hcl.example -> backend.hcl`
   - `platform/infra/environments/<env>/terraform.tfvars.example -> terraform.tfvars`
2. Initialize: `./platform/infra/scripts/tf.sh <env> init`
3. Plan: `./platform/infra/scripts/tf.sh <env> plan`
4. Apply: `./platform/infra/scripts/tf.sh <env> apply`

## Release flow

1. Staging: `./platform/infra/scripts/release.sh staging --image-tag "$(git rev-parse --short HEAD)"`
2. Promote: `./platform/infra/scripts/release.sh promote`

`release.sh promote` always runs production OpenTofu apply and then suspends staging.

## Canonical docs

- `platform/infra/scripts/README.md` - command surface
- `platform/infra/docs/release.md` - release flags and flow
- `platform/infra/docs/variables.md` - tfvars and secret/version behavior
- `platform/infra/docs/architecture.md` - structural model

## Notes

- Imperative provisioning scripts were removed; use OpenTofu apply.
- `tf.sh` is OpenTofu-only and fails fast without `tofu`.
- Artifact pruning keeps `10` versions per package by default (`PRUNE_ARTIFACT_KEEP_COUNT`).
- Frontend assets are built during Docker build (local buildx or Cloud Build).

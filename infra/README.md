# Local Pulse Terraform Infrastructure

This directory defines production and staging infrastructure for Local Pulse on Google Cloud.

## Goals

- Manage Cloud Run, Pub/Sub, IAM, load balancing, and domain mapping as code.
- Keep runtime rollouts and traffic shifting in `infra/deploy/scripts/` so deploys can remain staged and reversible.
- Operate fully from CLI without the GCP web UI.

## Layout

```text
infra/
  modules/                     # Reusable infra primitives
    artifact_registry/
    cloud_run_domain_mapping/
    cloud_run_service/
    lb_https/
    pubsub_push/
    secret_access/
    service_accounts/
  stacks/
    local_pulse/               # App-specific composition of modules
  environments/
    prod/                      # Prod root module + backend + tfvars
    staging/                   # Staging root module + backend + tfvars
  deploy/
    scripts/                   # Runtime deployment scripts (build/push/deploy)
    dockerfiles/               # Service Dockerfiles
    guides/                    # Deployment operational guides
  scripts/
    tf.sh                      # CLI wrapper for terraform commands
    export_runtime_config.sh   # Pull env/secret config from live Cloud Run
    release.sh                 # Terraform + deploy orchestration
  docs/
    *.md                       # Infra architecture/variables/release docs
```

## Prerequisites

- `terraform >= 1.7`
- `gcloud` authenticated to the target project
- A GCS bucket for Terraform state
- Secret Manager secrets already created (Terraform grants access but does not create secret payloads)

## Quickstart

1. Configure the environment files:
   - `infra/environments/<env>/backend.hcl` (from `backend.hcl.example`)
   - `infra/environments/<env>/terraform.tfvars` (from `terraform.tfvars.example`)
2. Initialize:
   - `./infra/scripts/tf.sh <env> init`
3. Plan:
   - `./infra/scripts/tf.sh <env> plan`
4. Apply:
   - `./infra/scripts/tf.sh <env> apply`
5. Read outputs:
   - `./infra/scripts/tf.sh <env> output`

`infra/scripts/tf.sh` uses local `terraform` when installed, otherwise falls back to `hashicorp/terraform:1.7.5` via Docker.

## Variable discovery from live production/staging

Use this when bootstrapping or reconciling Terraform vars with deployed services:

```bash
./infra/scripts/export_runtime_config.sh --environment prod
```

Then review:
- `infra/generated/prod/runtime-config.json`
- `infra/generated/prod/terraform.discovered.auto.tfvars.json`

## What Terraform manages

- API enablement for required GCP services
- Artifact Registry repository
- Dedicated service accounts and IAM roles
- Secret accessor grants per service account and secret
- Cloud Run services:
  - frontend
  - ingestion-api
  - enrichment-worker
  - model-service
  - admin-analytics
- Pub/Sub topic + authenticated push subscription to enrichment
- HTTPS load balancer for frontend + `/ingestion/*` path routing
- Cloud Run domain mapping for admin analytics

## What Terraform intentionally does not manage

- Revision-by-revision rollout and traffic percentages
- Smoke tests, canary, and rollback logic
- Database migrations

These stay in the deployment pipeline, not in stateful infra definitions.

## Recommended release flow

1. Build/push image digest(s).
2. Run DB migrations.
3. Deploy new revisions with `--no-traffic`.
4. Run smoke checks.
5. Shift traffic gradually and promote.
6. Roll back by traffic split if checks fail.

## Notes

- Current defaults keep `secret:latest` behavior for compatibility. Move to pinned versions per release when ready.
- `apps/agent` is intentionally excluded from this stack because it is not part of current prod deploy scope.

# Local Pulse Terraform Infrastructure

This directory defines production and staging infrastructure for Local Pulse on Google Cloud.

## Goals

- Manage Cloud Run, Pub/Sub, IAM, load balancing, and domain mapping as code.
- Keep runtime rollouts and traffic shifting in `platform/infra/deploy/scripts/` so deploys can remain staged and reversible.
- Operate fully from CLI without the GCP web UI.

## Source of truth

- Terraform is the source of truth for infrastructure shape (IAM, Pub/Sub, LB, domain mappings, Cloud Run service definitions).
- `platform/infra/deploy/scripts/` is for Cloud Run runtime template rollouts (build/push/deploy/env/resources/traffic).
- Cloud Run template drift (image/env/resources/scaling/traffic) is intentionally ignored by Terraform after service creation; this prevents IaC applies from overriding active runtime revisions.
- Legacy imperative infra scripts (`create-lb.sh`, `setup-pubsub.sh`, `setup-service-accounts.sh`, `admin_domain.sh`) are deprecated and guarded behind `ALLOW_IMPERATIVE_INFRA=1`.

## Layout

```text
platform/infra/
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
  scripts/
    tf.sh                      # CLI wrapper for terraform commands
    export_runtime_config.sh   # Pull env/secret config from live Cloud Run
    release.sh                 # Terraform + deploy orchestration
    release.sh staging         # Staging deploy
    release.sh promote         # Promote staging image to prod
    release.sh suspend-staging # Suspend staging services
  docs/
    *.md                       # Infra architecture/variables/release docs
    guides/                    # Operator runbooks and checklists
    archive/                   # Historical docs kept for reference
```

## Prerequisites

- `opentofu` (preferred) or `terraform >= 1.7`
- `gcloud` authenticated to the target project
- A GCS bucket for Terraform state
- Secret Manager secrets already created (Terraform grants access but does not create secret payloads)

## Quickstart

1. Configure the environment files:
   - `platform/infra/environments/<env>/backend.hcl` (from `backend.hcl.example`)
   - `platform/infra/environments/<env>/terraform.tfvars` (from `terraform.tfvars.example`)
2. Initialize:
   - `./platform/infra/scripts/tf.sh <env> init`
3. Plan:
   - `./platform/infra/scripts/tf.sh <env> plan`
4. Apply:
   - `./platform/infra/scripts/tf.sh <env> apply`
5. Read outputs:
   - `./platform/infra/scripts/tf.sh <env> output`

`platform/infra/scripts/tf.sh` uses local `tofu` or `terraform` when installed, otherwise falls back to `hashicorp/terraform:1.7.5` via Docker.

## Variable discovery from live production/staging

Use this when bootstrapping or reconciling Terraform vars with deployed services:

```bash
./platform/infra/scripts/export_runtime_config.sh --environment prod
```

Then review:
- `platform/infra/generated/prod/runtime-config.json`
- `platform/infra/generated/prod/terraform.discovered.auto.tfvars.json`

For staging runs, use:
- `platform/infra/scripts/release.sh staging`

Safety note:
Staging runbooks use the shared DB flow by default and keep production aliases intact unless explicitly updated.

Staging defaults are committed in `platform/infra/environments/staging/terraform.tfvars` and currently target:
- project `localpulse-469114`
- prefixed services (`staging-*`)
- domain `staging.localpulse.nl`
- LB static IP resource is protected with Terraform `prevent_destroy`
- admin analytics disabled (`enable_admin_analytics = false`)
- Cloud Run deletion protection disabled (`cloud_run_deletion_protection = false`) for ephemeral teardown

Staging release safety guard:
- `./platform/infra/scripts/release.sh staging` fails fast if DNS for `site_url` does not include the active staging LB HTTPS IP (`<lb_name_prefix>-https-fr`), preventing silent certificate and reachability regressions. Use `--skip-dns-check` only as break-glass.

## Current staging runtime (as of 2026-02-23)

- Service names: `staging-frontend`, `staging-enrichment-worker` (and optional `staging-admin-analytics`)
- Public frontend URL: `https://staging.localpulse.nl` (fallback: `https://staging-frontend-940133235587.europe-west1.run.app`)
- DB binding: staging services read DB credentials from GCP Secret Manager, not local `.env`.
  - shared-DB staging expects `SUPABASE_*:prod` (Secret Manager version alias)

Check live bindings:

```bash
gcloud run services describe staging-frontend \
  --project localpulse-469114 \
  --region europe-west1 \
  --format='yaml(spec.template.spec.containers[0].env)'
```

## What Terraform manages

- API enablement for required GCP services
- Artifact Registry repository
- Dedicated service accounts and IAM roles
- Secret accessor grants per service account and secret
- Cloud Run services:
  - frontend
  - enrichment-worker
  - admin-analytics (optional via `enable_admin_analytics`)
- Pub/Sub topic + authenticated push subscription to enrichment
- HTTPS load balancer for frontend + routed API paths (`/ingestion/*`, `/mcp*`) to the unified frontend runtime
- Cloud Run domain mapping for admin analytics
- Cloud Run domain mapping for MCP (optional via `enable_mcp_domain_mapping`, points to unified frontend runtime)

## What Terraform intentionally does not manage

- Revision-by-revision runtime template updates (image/env/resources/scaling)
- Traffic percentages
- Database migrations

These stay in the deployment pipeline, not in stateful infra definitions.

## Recommended release flow

1. Build/push image digest(s).
2. Run DB migrations.
3. Deploy new revisions with `--no-traffic`.
4. Shift traffic gradually and promote.
5. Roll back by traffic split if checks fail.

## Agent-first release commands

For this repo, treat release as a two-step flow:

1. Create/refresh ephemeral staging preview:

```bash
./platform/infra/scripts/release.sh staging --image-tag "$(git rev-parse --short HEAD)"
```

2. After staging sign-off, promote to prod (staging is suspended by default to keep DNS stable):

```bash
./platform/infra/scripts/release.sh promote
```

`release.sh promote` will:
- deploy the same image tag to prod (`--no-traffic --promote-latest`),
- always run production Terraform apply as part of promotion (no prod Terraform skip mode),
- reuse the same image tag (no rebuild) for prod,
- suspend staging Cloud Run services after successful promotion and remove staging LB forwarding rules (keeps reserved staging static IP for next release),
- prune Artifact Registry versions after release (keeps latest image per package by default),
- remove generated staging override artifacts.

## Notes

- For safety, production deploys should not use `secret:latest` (mutable). This repo defaults prod releases to Secret Manager version alias `prod`.
  - One-time setup: `./platform/infra/scripts/ensure_secret_aliases.sh --alias prod`
  - You can override per release with `--secret-version-default`, or per-secret via `SECRET_VERSION_<NAME>=<version|alias>`.
- Frontend deploy script builds `services/public-runtime/dist` locally (`bun install --frozen-lockfile && bun run build`) before Docker packaging.
- Ingest and MCP entrypoints are provided by the unified frontend runtime (`services/public-runtime`) in this stack.

## Notes on build speed

- Prefer `--build-cloudbuild` for fast, parallel, amd64 builds with registry caching.
- Prefer `--services <csv>` to avoid rebuilding/redeploying unaffected services.
- Promotion to prod should use `--skip-build` to reuse staging-built images.

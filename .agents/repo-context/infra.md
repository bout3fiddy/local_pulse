---
owner: platform
last_verified: 2026-02-23
---

# Infrastructure Context

## Release and deploy shape

- Canonical release script: `platform/infra/scripts/release.sh`.
- Standard release flow deploys enrichment -> frontend (admin optional); frontend is the unified public runtime for frontend + ingestion + MCP paths.
- Promote flow enforces production Terraform apply and then suspends staging.
- Staging releases can auto-detect changed services and write image pins to `platform/infra/environments/staging/service_images.auto.tfvars.json`.

## Terraform/deploy guardrails

- Cloud Run Terraform intentionally ignores some runtime drift; deploy scripts remain source of truth for service runtime knobs.
- Keep release/deploy flag parity across services to avoid cross-environment drift.
- Staging DNS/LB alignment checks are intentional safety rails; use bypass flags only as break-glass.
- Prefer script wrappers over ad-hoc `gcloud` commands for routine deploy operations.

## Commands

- Terraform wrapper: `./platform/infra/scripts/tf.sh <prod|staging> <init|plan|apply>`
- Release staging: `./platform/infra/scripts/release.sh staging`
- Promote: `./platform/infra/scripts/release.sh promote`
- Suspend staging: `./platform/infra/scripts/release.sh suspend-staging`

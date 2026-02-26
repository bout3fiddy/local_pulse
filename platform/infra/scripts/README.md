# Infra Scripts

Top-level orchestrators and utilities.

## Release workflows

- `platform/infra/scripts/release.sh staging`: deploy staging, write `platform/infra/generated/staging/staging-release-latest.json`.
- `platform/infra/scripts/release.sh promote`: promote the latest staging build to production (always runs production Terraform apply) and suspend staging after successful promotion.
- `platform/infra/scripts/release.sh suspend-staging`: suspend staging Cloud Run services and remove staging LB forwarding rules by default (keeps reserved staging static IP for next release).

## Utilities

- `platform/infra/scripts/tf.sh`: OpenTofu wrapper (requires local `tofu`; no terraform/docker fallback).
- `platform/infra/scripts/export_runtime_config.sh`: pull live Cloud Run config and generate tfvars suggestions.
- `platform/infra/scripts/ensure_secret_aliases.sh`: create/update Secret Manager aliases (recommended for prod pinning).
- `platform/infra/scripts/detect_changed_services.sh`: maps git diffs to service list for incremental deploys.
  - Service keys include: `base,frontend,enrichment,admin`.
- `platform/infra/scripts/prune_artifact_registry.sh`: deletes older Artifact Registry versions, keeping only the latest `--keep-count` per package.

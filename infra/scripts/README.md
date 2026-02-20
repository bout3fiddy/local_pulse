# Infra Scripts

Top-level orchestrators and utilities.

## Release workflows

- `infra/scripts/release.sh staging`: deploy staging, write `infra/generated/staging/staging-release-latest.json`.
- `infra/scripts/release.sh promote`: promote the latest staging build to production (always runs production Terraform apply) and suspend staging after successful promotion.
- `infra/scripts/release.sh suspend-staging`: suspend staging Cloud Run services and remove staging LB forwarding rules by default (keeps reserved staging static IP for next release).

## Utilities

- `infra/scripts/tf.sh`: terraform wrapper (local terraform or docker fallback).
- `infra/scripts/export_runtime_config.sh`: pull live Cloud Run config and generate tfvars suggestions.
- `infra/scripts/ensure_secret_aliases.sh`: create/update Secret Manager aliases (recommended for prod pinning).
- `infra/scripts/detect_changed_services.sh`: maps git diffs to service list for incremental deploys.
  - Service keys include: `base,frontend,ingestion,enrichment,model,mcp,admin`.
- `infra/scripts/prune_artifact_registry.sh`: deletes older Artifact Registry versions, keeping only the latest `--keep-count` per package.

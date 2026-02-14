# Infra Scripts

Top-level orchestrators and utilities.

## Release workflows

- `infra/scripts/release.sh staging`: deploy staging, write `infra/generated/staging/staging-release-latest.json`.
- `infra/scripts/release.sh promote`: promote the latest staging build to production (always runs production Terraform apply) and suspend staging unless `--keep-staging-running`.
- `infra/scripts/release.sh suspend-staging`: suspend staging Cloud Run services while preserving load balancer/static IP.

## Utilities

- `infra/scripts/tf.sh`: terraform wrapper (local terraform or docker fallback).
- `infra/scripts/export_runtime_config.sh`: pull live Cloud Run config and generate tfvars suggestions.
- `infra/scripts/ensure_secret_aliases.sh`: create/update Secret Manager aliases (recommended for prod pinning).
- `infra/scripts/detect_changed_services.sh`: maps git diffs to service list for incremental deploys.
  - Service keys include: `base,frontend,seo,ingestion,enrichment,model,admin`.

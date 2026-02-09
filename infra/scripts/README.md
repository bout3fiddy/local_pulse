# Infra Scripts

Top-level orchestrators and utilities.

## Release workflows

- `infra/scripts/release.sh`: Terraform + deploy orchestration (supports `--services` + Cloud Build).
- `infra/scripts/staging_release.sh`: shared-DB staging release wrapper.
- `infra/scripts/staging_preview_release.sh`: optional preview-branch staging wrapper.
- `infra/scripts/promote_preview_release.sh`: promote the last staging build to prod (suspends staging by default; pass `--keep-staging-running` to keep staging up).

## Utilities

- `infra/scripts/tf.sh`: terraform wrapper (local terraform or docker fallback).
- `infra/scripts/staging_suspend.sh`: suspend staging Cloud Run services (keeps LB/static IP for stable DNS).
- `infra/scripts/export_runtime_config.sh`: pull live Cloud Run config and generate tfvars suggestions.
- `infra/scripts/ensure_secret_aliases.sh`: create/update Secret Manager aliases (recommended for prod pinning).
- `infra/scripts/detect_changed_services.sh`: maps git diffs to service list for incremental deploys.

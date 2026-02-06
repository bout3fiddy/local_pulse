# Infra Docs

This folder contains operator-facing documentation for Terraform infrastructure and release workflows.

## Documents

- `infra/docs/architecture.md`: module/stack/environment structure and responsibilities.
- `infra/docs/variables.md`: where variables live, how they are mapped, and how to auto-discover them from live GCP.
- `infra/docs/release.md`: CLI release flow that combines Terraform + deploy scripts.
- `infra/docs/migration-from-deploy.md`: hard migration notes for moving deploy assets into `infra/deploy/`.

## Command index

- Default staging (shared prod DB): `./infra/scripts/staging_release.sh --image-tag "$(git rev-parse --short HEAD)"`
- Preview-branch staging (optional): `./infra/scripts/staging_preview_release.sh --image-tag "$(git rev-parse --short HEAD)"`
- Promote + teardown: `./infra/scripts/promote_preview_release.sh`
- Standard env release: `./infra/scripts/release.sh --environment <prod|staging>`
- Secret alias setup (recommended for prod): `./infra/scripts/ensure_secret_aliases.sh --alias prod`

# Infra Docs

This folder contains operator-facing documentation for Terraform infrastructure and release workflows.

## Documents

- `platform/infra/docs/architecture.md`: module/stack/environment structure and responsibilities.
- `platform/infra/docs/variables.md`: where variables live, how they are mapped, and how to auto-discover them from live GCP.
- `platform/infra/docs/release.md`: CLI release flow that combines Terraform + deploy scripts.
- `platform/infra/docs/guides/`: operator-facing runbooks and checklists.
- `platform/infra/docs/archive/`: historical notes kept for reference.

## Command index

- Staging release: `./platform/infra/scripts/release.sh staging --image-tag "$(git rev-parse --short HEAD)"`
- Promote to production: `./platform/infra/scripts/release.sh promote` (defaults to the latest staging image and suspends staging)
- Suspend staging services: `./platform/infra/scripts/release.sh suspend-staging`
- Secret alias setup (recommended for prod): `./platform/infra/scripts/ensure_secret_aliases.sh --alias prod`

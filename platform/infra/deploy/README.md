# Deploy Assets

This folder contains deployment-time assets used by `platform/infra/scripts/release.sh`.

## Layout

- `platform/infra/deploy/dockerfiles/`: service Dockerfiles.
- `platform/infra/deploy/scripts/`: per-service deploy scripts and shared helpers (Cloud Run).
- `platform/infra/deploy/cloudbuild.yaml`: Cloud Build definition for parallel amd64 builds.
- `platform/infra/deploy/logs/`: local deploy logs (ignored by git).

## Entry points

- Unified release: `./platform/infra/scripts/release.sh`
- Direct deploy (advanced): `./platform/infra/deploy/scripts/gcp.sh`

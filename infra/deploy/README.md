# Deploy Assets

This folder contains deployment-time assets used by `infra/scripts/release.sh`.

## Layout

- `infra/deploy/dockerfiles/`: service Dockerfiles.
- `infra/deploy/scripts/`: per-service deploy scripts and shared helpers (Cloud Run).
- `infra/deploy/cloudbuild.yaml`: Cloud Build definition for parallel amd64 builds.
- `infra/deploy/logs/`: local deploy logs (ignored by git).

## Entry points

- Unified release: `./infra/scripts/release.sh`
- Direct deploy (advanced): `./infra/deploy/scripts/gcp.sh`
- Targeted SEO SSR deploy: `./infra/deploy/scripts/seo_site.sh`

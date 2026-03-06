---
owner: platform
last_verified: 2026-03-06
---

# Infrastructure Context

## Hosting

- Production runs on Railway. GCP/Terraform infrastructure has been removed.
- Runtime topology: `frontend` (unified public runtime) and `enrichment-worker`.
- Dockerfiles live in `platform/infra/deploy/dockerfiles/`.
- Environment variables and secrets are managed through the Railway dashboard.

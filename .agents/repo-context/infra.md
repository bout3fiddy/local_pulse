---
owner: platform
last_verified: 2026-04-18
---

# Infrastructure Context

## Hosting

- Production runs on Railway.
- Runtime topology: a single `frontend` service (built from `Dockerfile.backend`) serving the SolidJS SPA and the Hono-on-Bun API, plus a `pg-backup` service for nightly R2 dumps and the `Postgres-DMF1` database.
- Dockerfiles live in `platform/infra/deploy/dockerfiles/` (`Dockerfile.backend` for the app, `Dockerfile.pgbackup` for backups). The retired Python `Dockerfile.frontend` was deleted in WP-14.
- Environment variables and secrets are managed through the Railway dashboard.

# Local Pulse Infrastructure

Production hosting runs on Railway. Dockerfiles live in `platform/infra/deploy/dockerfiles/`.

Runtime topology: `frontend` (public runtime, ingestion APIs, MCP) and `enrichment-worker`.

Environment variables and secrets are managed through the Railway dashboard.

# Hard Migration Notes (Historical)

## Result

Deployment assets were hard-migrated from the old root `deploy/` path to `platform/infra/deploy/`.

New canonical paths:
- `platform/infra/deploy/scripts/`
- `platform/infra/deploy/dockerfiles/`
- `platform/infra/docs/guides/`
- `platform/infra/deploy/logs/`

The old root `deploy/` directory has been removed.

## What changed

- Script and Dockerfile references were updated across:
  - `README.md`
  - `AGENTS.md`
  - `docker-compose.yml`
  - tests under `tests/deploy/` and `tests/enrichment/`
  - infra release automation (`platform/infra/scripts/release.sh`)
- Operator documentation now points to `platform/infra/deploy/*`.

## Operational impact

- Use `platform/infra/scripts/release.sh` for end-to-end release flow.
- Use `platform/infra/deploy/scripts/*` for direct per-service operations.
- Treat any old `deploy/*` command in notes as obsolete.

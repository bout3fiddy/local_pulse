# Hard Migration Notes (Historical)

## Result

Deployment assets were hard-migrated from the old root `deploy/` path to `infra/deploy/`.

New canonical paths:
- `infra/deploy/scripts/`
- `infra/deploy/dockerfiles/`
- `infra/docs/guides/`
- `infra/deploy/logs/`

The old root `deploy/` directory has been removed.

## What changed

- Script and Dockerfile references were updated across:
  - `README.md`
  - `AGENTS.md`
  - `docker-compose.yml`
  - tests under `tests/deploy/` and `tests/enrichment/`
  - infra release automation (`infra/scripts/release.sh`)
- Operator documentation now points to `infra/deploy/*`.

## Operational impact

- Use `infra/scripts/release.sh` for end-to-end release flow.
- Use `infra/deploy/scripts/*` for direct per-service operations.
- Treat any old `deploy/*` command in notes as obsolete.

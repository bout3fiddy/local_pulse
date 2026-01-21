# Agent Notes for Local Pulse

## Devcontainer networking
- Inside the devcontainer, `localhost` refers to the container, not the host machine.
- To access host services (e.g., dev servers running on the host), use `host.docker.internal` instead of `localhost`.
- Example: `http://host.docker.internal:3100` for the admin frontend, `http://host.docker.internal:8002` for the admin API.
- Vite configs have `allowedHosts: ['host.docker.internal']` to permit browser access from within the container.

## Git hooks
- pre-commit is no longer used in this repo. Use `prek` with the existing `.pre-commit-config.yaml`.
- Install hooks with `uv run prek install -f` (especially if pre-commit hooks were installed previously).
- Run hooks with `uv run prek run --all-files` or `uv run prek run --files <paths>`.

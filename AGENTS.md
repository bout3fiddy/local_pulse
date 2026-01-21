# Agent Notes for Local Pulse

## Git hooks
- pre-commit is no longer used in this repo. Use `prek` with the existing `.pre-commit-config.yaml`.
- Install hooks with `prek install -f` (especially if pre-commit hooks were installed previously).
- Run hooks with `uv run prek run --all-files` or `uv run prek run --files <paths>`.

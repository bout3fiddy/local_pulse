# Infrastructure Agent Notes

Use this file for work in `platform/infra`.

## Focus areas

- Terraform stacks/modules, deploy scripts, release orchestration, and environment-specific runtime config.

## Guardrails

- Use repository scripts (`tf.sh`, `release.sh`, deploy scripts) before ad-hoc cloud commands.
- Treat deploy scripts as source of truth for runtime Cloud Run knobs where Terraform ignores drift.
- Keep staging/prod environment resolution explicit to prevent cross-environment operations.
- Preserve release safety rails (Terraform apply requirements, DNS/LB checks, staging suspend semantics).
- For Python infra scripts, only keep `from __future__ import annotations` when runtime-safe typing depends on postponed evaluation (for example unquoted forward references or `TYPE_CHECKING`-only type imports).

## Commands

- `./platform/infra/scripts/tf.sh <prod|staging> init|plan|apply`
- `./platform/infra/scripts/release.sh staging`
- `./platform/infra/scripts/release.sh promote`
- `./platform/infra/scripts/release.sh suspend-staging`

## Deep links

- `../.agents/repo-context/infra.md`
- `../.agents/repo-context/index.md`

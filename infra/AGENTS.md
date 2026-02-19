# Infrastructure Agent Notes

Use this file for work in `infra`.

## Focus areas

- Terraform stacks/modules, deploy scripts, release orchestration, and environment-specific runtime config.

## Guardrails

- Use repository scripts (`tf.sh`, `release.sh`, deploy scripts) before ad-hoc cloud commands.
- Treat deploy scripts as source of truth for runtime Cloud Run knobs where Terraform ignores drift.
- Keep staging/prod environment resolution explicit to prevent cross-environment operations.
- Preserve release safety rails (Terraform apply requirements, DNS/LB checks, staging suspend semantics).

## Commands

- `./infra/scripts/tf.sh <prod|staging> init|plan|apply`
- `./infra/scripts/release.sh staging`
- `./infra/scripts/release.sh promote`
- `./infra/scripts/release.sh suspend-staging`

## Deep links

- `../.agents/repo-context/infra.md`
- `../.agents/repo-context/index.md`

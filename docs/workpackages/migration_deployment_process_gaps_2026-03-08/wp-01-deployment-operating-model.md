# Deployment Operating Model and Source of Truth

## Metadata

- Created date: 2026-03-08
- Parent ticket: MAK-234
- Status: Done 2026-03-08
- Depends on: resolved decisions in `overview.md`
- Scope: choose and codify the authoritative deployment model for Railway-era operations

## Background

The repository currently stops at CI:

- `.github/workflows/test.yml` provides lint and test coverage.
- `railway.toml` provides only shared defaults.
- `platform/infra/AGENTS.md` explicitly says per-service overrides live in the Railway dashboard.

That leaves the actual deployment model underspecified inside the repo. The operating decision is now:

- deploy directly from `main`
- use Railway CLI as the canonical operator path

This WP turns that decision into repo-owned documentation and guardrails.

## Goals

- Define the canonical release path for production.
- Decide how much of Railway configuration must be represented in the repository.
- Make the resulting process discoverable in infra docs and contributor guidance.

## Non-Goals

- Building a custom deploy orchestrator if Railway-native behavior remains acceptable.
- Making dashboard-only changes without recording the chosen operating contract in the repo.

### WP-01 Define the deployment operating model and source of truth [Status: Done 2026-03-08]

- Issue:
  - Severity: High
  - The repository contains CI and baseline Railway defaults, but not a clear, authoritative deployment process.
  - The chosen model is now direct deploys from `main` via Railway CLI, but the repo still contains older wording that implies dashboard-only behavior or staged release flow.

- Needs:
  - One explicit repository statement for the production release path.
  - One explicit repository statement that Railway CLI is the canonical operator interface.
  - An explicit statement of what `railway.toml` does and does not own.
  - Repository documentation updated to match that answer.

- How:
  1. Audit `railway.toml` and decide its bounded role in the CLI-driven workflow:
     - shared checked-in defaults only
     - or expanded non-secret deploy defaults where the Railway platform supports them
  2. Update `railway.toml` comments and defaults so the file itself explains that role.
  3. Update repository guidance so the chosen model is obvious in:
     - `README.md`
     - `platform/infra/AGENTS.md`
     - any deploy-specific work-package docs or tests that still imply the wrong model
  4. Rewrite guidance so routine deployment is described in CLI terms, for example `railway up`, instead of vague dashboard-only language.
  5. Keep any dashboard-only settings framed as one-time setup or environment configuration, not as the canonical release path.
  6. Remove or rewrite references that still imply staged promotion or an undefined dashboard-driven release flow.

- Why this approach:
  - The rest of the deployment-process work cannot be scoped correctly until the target operating model is fixed.
  - This prevents accidental drift between what the team thinks happens and what Railway actually does.

- Recommendation rationale:
  - Repository guidance should state the deploy model once and state it precisely.
  - Avoid partial, fallback-style operational docs that describe multiple competing workflows as if they are all active.

- Desired outcome:
  - Any engineer can answer "how does code reach production?" by reading the repo.
  - The chosen model is consistent across docs, tests, and infra guidance.

- Non-destructive tests:
  - `rg -n "staging|promote|auto-deploy|dashboard" README.md platform/infra docs/workpackages/migration_deployment_process_gaps_2026-03-08`
  - Review the updated docs for one unambiguous deployment narrative.

- Files by type:
  - Likely modified: `README.md`
  - Likely modified: `railway.toml`
  - Likely modified: `platform/infra/AGENTS.md`
  - Likely modified: `tests/deploy/test_mcp_release_wiring.py`
  - Likely modified: `docs/workpackages/migration_deployment_process_gaps_2026-03-08/overview.md`

- Implementation status (2026-03-08):
  - Updated `railway.toml` to describe the checked-in Railway contract as shared CLI-driven defaults, not a full per-service source of truth.
  - Updated `README.md`, `platform/infra/AGENTS.md`, and `platform/infra/README.md` to make Railway CLI the canonical release path and to document the production rollout order from the repo root.
  - Tightened deploy guardrails in `tests/deploy/test_mcp_release_wiring.py` so the docs/config contract is mechanically enforced.

- Why this works:
  - The repo now says one thing everywhere: deploy from the repo root with Railway CLI, and treat dashboard state as setup/inspection rather than the daily operator workflow.
  - `railway.toml` is explicitly bounded to shared defaults, so its role no longer conflicts with per-service config that Railway stores outside the file.

- Proof / validation:
  - `uv run pytest tests/deploy/test_mcp_release_wiring.py tests/enrichment/test_enrichment_dockerfile.py tests/enrichment/test_api.py tests/frontend/test_frontend_main.py tests/shared/test_workos_auth.py`
    - Result: `33 passed`
  - `railway up --service queue-worker --ci -m 'Branch deploy: runtime auth deps and startup migration rollout'`
    - Result: deployment `0a46dbe5-80e3-4860-85c7-990c66ce650a` `SUCCESS`
  - `railway up --service enrichment-worker --ci -m 'Branch deploy: auth deps plus queue-worker-owned schema verification'`
    - Result: deployment `6f064a5d-e133-4483-abd0-91dcaff3eafa` `SUCCESS`
  - `railway up --service frontend --ci -m 'Branch deploy: frontend auth deps and schema verification rollout'`
    - Result: deployment `795ea22d-22b9-46c4-a593-288e364c4fd1` `SUCCESS`

- How to test:
  - Read `README.md`, `platform/infra/README.md`, `platform/infra/AGENTS.md`, and `railway.toml` and confirm they all describe Railway CLI as the canonical production deploy path.
  - Run `railway service status --all --json` from the repo root and confirm the three app services are healthy in production.

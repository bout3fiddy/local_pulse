# Validation, Rollback, and Runbooks

## Metadata

- Created date: 2026-03-08
- Parent ticket: MAK-234
- Status: Done 2026-03-08
- Depends on: WP-01, WP-02, WP-03
- Scope: add the missing deploy validation, rollback, and operator runbook coverage for the chosen Railway process

## Background

The current repository has CI and health endpoints, but not a complete deploy runbook that matches current Railway operations:

- There is no checked-in deploy or post-deploy workflow.
- Rollback guidance is not established in the repo as the canonical procedure.
- README deployment notes still reflect outdated production variables and assumptions.
- Validation expectations now need to match a direct-from-`main`, Railway-CLI-driven release path with startup-time migrations.

## Goals

- Define what must be checked before and after deployment.
- Define rollback expectations and the authoritative rollback path.
- Leave the repository with a deploy/runbook surface that matches reality.

## Non-Goals

- Building a full custom deployment platform on top of Railway.
- Documenting multiple rollback procedures as equally authoritative.

### WP-04 Add deploy validation, rollback coverage, and operator runbooks [Status: Done 2026-03-08]

- Issue:
  - Severity: Medium
  - The repository does not currently own a clear post-cutover validation and rollback story.
  - The missing process details now need to be shaped around the chosen deploy model, migration flow, and Railway CLI operating path.

- Needs:
  - A documented validation checklist for the chosen release path.
  - A documented rollback path with clear operator steps.
  - Updated README and infra docs that match the chosen operational contract.

- How:
  1. Based on the chosen deploy model, define the required release checks:
     - pre-merge or pre-release validation
     - post-deploy smoke checks
     - service-level health verification
     - migration verification where applicable
  2. Define one Railway CLI oriented rollback path as canonical, while documenting any necessary dashboard fallback only as backup context.
  3. Update repository docs and any guardrail tests so they reflect the chosen operating model.
  4. Remove outdated deployment notes that still reference pre-cutover assumptions.

- Why this approach:
  - Deployment guidance is only useful if it matches the real operator path during a release or incident.
  - Validation and rollback must be designed after the deploy model and migration model are decided.

- Recommendation rationale:
  - Prefer one canonical runbook with concrete checks over a collection of partial notes.
  - Validation should be specific enough to catch broken deploys, but not so broad that it recreates the deleted GCP release machinery.

- Desired outcome:
  - The repository contains a practical, current deploy runbook for Railway-era operations.
  - Engineers know how to validate a release and how to back it out.

- Non-destructive tests:
  - `rg -n "rollback|health|smoke|deploy|Railway" README.md platform/infra docs/workpackages/migration_deployment_process_gaps_2026-03-08 tests/deploy`
  - Execute the documented validation checklist against a non-production environment or rehearsal deploy.

- Files by type:
  - Likely modified: `README.md`
  - Likely modified: `platform/infra/AGENTS.md`
  - Likely modified: `tests/deploy/test_mcp_release_wiring.py`
  - Likely added or modified: deployment runbook docs under this work-package folder or infra docs

- Implementation status (2026-03-08):
  - Updated `README.md` and `platform/infra/README.md` with a Railway-era validation and rollback runbook that matches the direct CLI deploy model.
  - Updated `platform/infra/AGENTS.md` and deploy tests so the canonical rollout order, health checks, and rollback commands are explicit and enforced.
  - Executed the production release path from this branch and verified all three app services after rollout.

- Why this works:
  - The repository now contains a concrete operator path instead of implicit knowledge: deploy order, health checks, and rollback commands all match the live Railway setup.
  - Validation is tied to the real production topology, so the runbook checks the migration owner, both HTTP services, and the public health endpoint.

- Proof / validation:
  - `railway service status --all --json`
    - Result: `queue-worker`, `enrichment-worker`, and `frontend` all `SUCCESS`
  - `curl -fsS https://localpulse.nl/health`
    - Result: `{"status":"healthy","service":"Local Pulse","database":"connected"}`
  - `railway deployment list --service frontend --limit 2 --json`
    - Result: latest deployment `795ea22d-22b9-46c4-a593-288e364c4fd1` `SUCCESS`
  - `railway deployment list --service enrichment-worker --limit 2 --json`
    - Result: latest deployment `6f064a5d-e133-4483-abd0-91dcaff3eafa` `SUCCESS`
  - `railway deployment list --service queue-worker --limit 2 --json`
    - Result: latest deployment `0a46dbe5-80e3-4860-85c7-990c66ce650a` `SUCCESS`

- How to test:
  - Follow the deploy order documented in `platform/infra/README.md`: `queue-worker`, then `enrichment-worker`, then `frontend`.
  - After deploy, run `railway service status --all --json`, inspect each service’s latest logs, and hit `https://localpulse.nl/health`.
  - Rehearse the rollback commands in a non-production environment with `railway redeploy --service <service> --yes` using the last known good source.

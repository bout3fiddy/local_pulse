# Deployment Process Gaps After Railway Cutover

## Execution Directive (Standard)

```text
start implementing fixes per work package: docs/workpackages/migration_deployment_process_gaps_2026-03-08/

if a directory path is provided:
- scan all markdown files in that directory
- read `overview.md` first
- continue from the first non-done `WP-*` status across the directory

if the `Blocking Open Questions` section in `overview.md` is non-empty:
- stop immediately
- do not start any `WP-*`
- report that this work package set is not ready
- collect the missing human decisions
- update `overview.md`
- clear the blocking section before starting implementation

ensure changes are non-destructive.
the app is locally hosted at http://localhost:8080, started via `docker compose up`.
use playwright/browser tooling to validate runtime behavior and impact.

when each work package item is implemented:
- update that WP section with:
  - updated Recommendation rationale
  - Implementation status (YYYY-MM-DD)
  - Why this works
  - Proof / validation
  - How to test
- mark the WP title status line as [Status: Done YYYY-MM-DD]
- update `overview.md` rollup row for that `WP-*` with status, last-updated date, proof pointer, and next action

commit and push periodically as coherent checkpoints.

when all work packages are done:
- run the PR review remediation loop until:
  - all required checks pass
  - no new actionable review comments remain
- execute the chosen release path for this deployment model
- only after that release path succeeds, update Linear issue `MAK-234` and move it to In Review
- if a dedicated child issue is created later, replace the `MAK-234` reference in this directory before close-out

this command may be repeated.
if a release already exists for this work package set, treat repeats as continuation signals for the first non-done item.

default to hard cutovers; do not add fallback branches or compatibility shims unless explicitly approved with owner, removal date, and tracking issue.
```

## Metadata

- Created date: 2026-03-08
- Parent ticket: MAK-234
- Scope: close the remaining deployment-process gaps after the GCP to Railway cutover
- Input sources:
  - `.github/workflows/test.yml`
  - `railway.toml`
  - `platform/infra/AGENTS.md`
  - `README.md`
  - `src/local_pulse/enrichment_worker/api.py`
  - `src/local_pulse/public_runtime/repositories/search_telemetry_repository.py`
  - `src/local_pulse/mcp/repositories/ingest_run_repository.py`
  - `docs/specs/infra-migration/010-wp-10-railway-service-configuration.md`
  - `docs/specs/infra-migration/011-wp-11-railway-github-auto-deploy.md`
- Constraints:
  - GCP migration is already considered complete
  - Do not recreate the deleted GCP release pipeline
  - Railway CLI is the canonical operator path for routine deployments
  - Per-service Railway state may still exist outside the repo, but repository docs and validation must reflect the CLI-driven process

## Background

The repository reflects a completed platform cutover away from GCP, but the deployment process still has unresolved gaps:

- CI exists, but repository-owned deploy orchestration does not.
- `railway.toml` only defines shared defaults; real service overrides still live outside the repo.
- Production topology is ambiguous: docs still describe a separate `queue-worker`, while the enrichment API currently starts the job queue on boot.
- Runtime code already expects schema migrations to be applied, but the deployment process does not define who applies them or when.
- README and infra guidance still drift from the current platform and runtime expectations.

This work package set is intended to close those gaps without reopening the completed GCP migration.

## Overarching Goals

- Make the current deployment process explicit, reproducible, and internally consistent.
- Resolve topology and migration ambiguity before more operational work accumulates around the wrong model.
- Add deploy-time validation, smoke-check, and rollback guidance that matches the chosen Railway operating model.

## Non-Goals

- Rebuilding the old GCP release tooling.
- Re-running the broader platform migration to Railway, WorkOS, or R2.
- Changing application product behavior outside the deploy/runtime boundary.

## Readiness

This work package set is ready to start.

The former blocking questions have been answered and the blocking section is cleared.

## Resolved Decisions

1. Deploy model:
   - Production deploys directly from `main`.
   - The preferred operator path is Railway CLI, for example `railway up`.

2. Runtime topology:
   - `queue-worker` remains a separate service outside the HTTP `enrichment-worker`.

3. Schema migration ownership:
   - Production migrations run during service startup.
   - `queue-worker` is the sole migration-owning service.
   - `frontend` and `enrichment-worker` do not execute DDL on startup.

4. Operator interface and deploy contract:
   - Railway CLI is the canonical operating surface.
   - Follow-up work should document and validate the CLI-driven process rather than treating the Railway dashboard as the day-to-day deploy interface.

## Blocking Open Questions

None. Cleared on 2026-03-08.

## Work Package Rollup

| WP ID | Status | Last updated | Proof / validation pointer | Next action |
|---|---|---|---|---|
| [WP-01](wp-01-deployment-operating-model.md) | Done | 2026-03-08 | README + `railway.toml` + infra docs updated; Railway deploys succeeded | None |
| [WP-02](wp-02-runtime-topology-and-entrypoints.md) | Done | 2026-03-08 | Dedicated `queue_consumer` entrypoint shipped in Railway deployment `0a46dbe5-80e3-4860-85c7-990c66ce650a` | None |
| [WP-03](wp-03-production-migration-flow.md) | Done | 2026-03-08 | Shared migration runner shipped; queue-worker migrations verified in live logs | None |
| [WP-04](wp-04-validation-rollback-and-runbooks.md) | Done | 2026-03-08 | Runbooks updated; all Railway services healthy; external health check passed | None |

## Release Outcome

- Railway branch deploys completed successfully in canonical order:
  - `queue-worker`: `0a46dbe5-80e3-4860-85c7-990c66ce650a`
  - `enrichment-worker`: `6f064a5d-e133-4483-abd0-91dcaff3eafa`
  - `frontend`: `795ea22d-22b9-46c4-a593-288e364c4fd1`
- `railway service status --all --json` now shows `queue-worker`, `enrichment-worker`, and `frontend` all `SUCCESS`.
- `curl -fsS https://localpulse.nl/health` returned `{"status":"healthy","service":"Local Pulse","database":"connected"}` on 2026-03-08.

## Work Package Index

- [WP-01](wp-01-deployment-operating-model.md): define the deployment operating model and the repository versus dashboard source of truth.
- [WP-02](wp-02-runtime-topology-and-entrypoints.md): align the Railway runtime topology, start commands, and executable entrypoints.
- [WP-03](wp-03-production-migration-flow.md): define and implement the production schema migration flow.
- [WP-04](wp-04-validation-rollback-and-runbooks.md): add validation, rollback, and runbook coverage that matches the chosen deployment model.

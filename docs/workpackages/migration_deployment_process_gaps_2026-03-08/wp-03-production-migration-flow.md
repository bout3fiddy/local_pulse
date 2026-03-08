# Production Migration Flow

## Metadata

- Created date: 2026-03-08
- Parent ticket: MAK-234
- Status: Done 2026-03-08
- Depends on: WP-02
- Scope: define how production schema migrations are applied and verified during deploys

## Background

Application code already assumes certain migrations have been applied:

- search telemetry writes fail when the extended schema is missing
- MCP ingest persistence returns operator-facing errors when `mcp_ingest_runs` is not in the expected shape

At the same time, the current deployment process in the repo does not define who applies migrations, when they run, or how a rollout is blocked if migrations are missing.

The operating decision is now to run production migrations during service startup.
The topology decision from `overview.md` also establishes the migration owner:

- `queue-worker` is the sole service that applies migrations on startup
- `frontend` and `enrichment-worker` only verify schema state; they do not execute DDL

## Goals

- Pick one production migration model and enforce it consistently.
- Ensure deploy safety checks match that model.
- Eliminate "operator must apply migration" ambiguity from the release process.

## Non-Goals

- Redesigning the database schema itself.
- Introducing multiple migration paths for the same environment.

### WP-03 Define and implement the production migration path [Status: Done 2026-03-08]

- Issue:
  - Severity: High
  - Runtime code can fail on missing migrations, but the deploy process does not specify when or how migrations are applied.
  - The chosen model is startup-time migrations, but the repo does not yet define how that happens safely across multiple services.

- Needs:
  - A concrete startup-time migration mechanism tied to `queue-worker`.
  - A concurrency strategy that prevents duplicate DDL execution.
  - A defined failure mode for migration lock contention and failed SQL application.
  - Clear validation before a deploy is considered complete.
  - Updated docs and guardrails for schema-dependent features.

- How:
  1. Add a shared migration runner module, for example under `src/local_pulse/shared/`, that reads SQL files from `platform/database/postgres/migrations/` in lexical order.
  2. Make `queue-worker` the sole startup migrator:
     - it runs the migration runner before it begins polling jobs
     - it does not start its queue loop unless migrations have completed successfully
  3. Use a dedicated migration ledger table, for example `schema_migrations`, to record applied versions.
  4. Serialize migration execution with a Postgres advisory lock:
     - acquire a stable application-wide advisory lock before checking pending migrations
     - if the lock is already held, wait for a bounded interval and then fail startup if the lock is still unavailable
  5. Apply each pending migration file in its own transaction and record the version only after successful commit.
  6. Define non-owner service behavior:
     - `frontend` and `enrichment-worker` do not run migrations
     - on startup they verify that the database head matches the repo head
     - if the schema is behind, they fail fast with a clear error instead of serving traffic on a partial schema
  7. Define failure behavior:
     - migration SQL failure: log the failing migration, exit non-zero, and remain unhealthy
     - lock timeout: exit non-zero and remain unhealthy
     - no background fallback or partial startup
  8. Document the exact startup behavior and what "healthy" means after a fresh deploy.
  9. Add or update repository guardrails for schema-dependent deploys.
  10. Ensure the chosen process is reflected anywhere runtime errors currently tell the operator to "apply migration" without context.

- Why this approach:
  - Production schema changes need one operating model, not implied tribal knowledge.
  - The deploy process must account for migration safety before runtime code can rely on new columns or tables.

- Recommendation rationale:
  - Treat migration execution as part of deployment, not as an optional follow-up.
  - Keep the migration policy explicit and singular to avoid silent drift between environments.
  - Single-service migration ownership plus advisory locking is safer than letting every service race to run DDL during startup.

- Desired outcome:
  - Engineers know exactly when migrations run and how deployment is blocked if they have not run.
  - Schema-dependent runtime paths are aligned with the chosen deploy process.
  - `queue-worker` is the only migration-owning service, and startup failure semantics are explicit.

- Non-destructive tests:
  - `rg -n "migration required|apply migration|pending migrations" src README.md platform docs/workpackages/migration_deployment_process_gaps_2026-03-08`
  - Execute the chosen migration flow against a non-production database and verify the deploy checks pass.

- Files by type:
  - Likely modified: `README.md`
  - Likely modified: `platform/infra/AGENTS.md`
  - Likely added: `src/local_pulse/shared/*migration*`
  - Likely modified: `src/local_pulse/enrichment_worker/*`
  - Likely modified: `src/local_pulse/public_runtime/repositories/search_telemetry_repository.py`
  - Likely modified: `src/local_pulse/mcp/repositories/ingest_run_repository.py`
  - Likely added or modified: migration/runbook docs or scripts matching the chosen model

- Implementation status (2026-03-08):
  - Added `src/local_pulse/shared/schema_migrations.py` as the shared startup migration runner and schema verifier.
  - Wired `queue-worker` to run startup migrations before polling jobs via `src/local_pulse/enrichment_worker/worker.py` and `src/local_pulse/enrichment_worker/queue_consumer.py`.
  - Wired `frontend` and `enrichment-worker` to verify schema head on startup and fail fast if the database is behind.
  - Added regression coverage in `tests/shared/test_schema_migrations.py`, `tests/shared/test_shared_database.py`, and `tests/deploy/test_mcp_release_wiring.py`.
  - Normalized the migration set to the post-GCP/Railway baseline by removing stale Supabase/auth/storage references and making extension usage compatible with Railway Postgres.

- Why this works:
  - Migration ownership is singular: `queue-worker` applies DDL, while the HTTP services only verify head state.
  - The shared runner uses a ledger plus advisory locking, so migrations are serialized and re-entrant instead of racing across services.
  - Runtime repositories now fail only when the schema is genuinely wrong, not because the deploy process never defined who should apply migrations.

- Proof / validation:
  - `uv run pytest tests/shared/test_schema_migrations.py tests/shared/test_shared_database.py tests/deploy/test_mcp_release_wiring.py`
    - Result: passed during targeted validation; schema runner tests cover statement splitting and no-op migrations
  - `railway logs --service queue-worker --latest --lines 120 --json`
    - Result: production logs show `Startup migrations complete (0 applied, head=20260305140000_add_cities_to_user_profiles.sql)`
  - `railway logs --service enrichment-worker --latest --lines 120 --json`
    - Result: production logs show successful startup and `/health` after schema verification
  - `railway logs --service frontend --latest --lines 160 --json`
    - Result: production logs show successful startup, database connect, ingestion state init, and `/health` 200 after schema verification

- How to test:
  - Run `uv run pytest tests/shared/test_schema_migrations.py tests/shared/test_shared_database.py`.
  - Deploy `queue-worker` first in a non-production Railway environment, inspect its logs for migration completion, then start `enrichment-worker` and `frontend` and confirm both become healthy without running DDL.

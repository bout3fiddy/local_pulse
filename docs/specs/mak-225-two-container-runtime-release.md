# MAK-225 Follow-up: Two-Container Runtime + Staging Release Gate

## Scope
Finish the remaining consolidation work so Local Pulse runs with a two-app-container topology:

- `frontend` (unified public runtime: frontend routes + ingestion API + MCP transport)
- `enrichment-worker` (inference/enrichment, isolated CPU/memory profile)

`admin-analytics` remains optional and independent.

## Product/Architecture Decisions (locked)
- Structured dedupe stays direct-field based (title/venue/date/location/url); no compile/search-blob dedupe path.
- Inference keeps separate resource requirements in the enrichment worker.
- No dedicated `ingestion-api` or `mcp-service` Cloud Run services after this change.

## Migration Impact
- No new DB schema migration is required for this consolidation.
- Existing applied migrations from MAK-224 remain the source of truth:
  - `20260223143000_add_structured_dedupe_indexes.sql`
  - `20260223170000_drop_legacy_embedding_columns.sql`

## Work Packages

### WP-1 Unified Public App Runtime
- [x] Add a unified public app entrypoint used by Cloud Run `frontend`.
- [x] Mount ingestion upload routes in unified app with compatibility paths:
  - [x] `/api/v1/*`
  - [x] `/ingestion/api/v1/*`
- [x] Mount MCP transport in unified app on `/mcp` without root/health route conflicts.
- [x] Ensure startup/shutdown initializes ingestion app state in unified runtime.
- [x] Keep frontend SPA/static behavior unchanged.
- [x] Update frontend runtime image/deploy wiring to include ingestion + MCP code/dependencies.

### WP-2 Terraform: Two-Container Topology
- [x] Remove `ingestion-api` Cloud Run resource from stack.
- [x] Remove `mcp-service` Cloud Run resource from stack.
- [x] Move required ingestion/MCP env vars and secrets to `frontend` Cloud Run service.
- [x] Update service account roles/bindings for unified frontend responsibilities.
- [x] Update Pub/Sub publisher bindings to use unified frontend service account.
- [x] Keep enrichment worker auth/invoker path valid after consolidation.
- [x] Preserve optional admin analytics behavior.

### WP-3 Build/Deploy/Release Pipeline Consolidation
- [x] Update Cloud Build config service matrix to: `base,frontend,enrichment,admin`.
- [x] Update changed-service detector so ingestion/MCP code changes map to `frontend`.
- [x] Update release orchestration/preflight/deploy/suspend scripts for unified topology.
- [x] Add compatibility handling for legacy ingestion/MCP deploy flags where practical.
- [x] Update runtime drift checks to match the new service set.

### WP-4 Documentation + Agent Context
- [x] Update infra docs (`infra/README.md`, `infra/docs/release.md`, `infra/docs/architecture.md`, related docs) to reflect two-container runtime.
- [x] Update root `AGENTS.md` and `.agents/repo-context/infra.md` topology/release guidance.
- [x] Remove stale model-service + split-runtime wording in touched docs.

### WP-5 Validation, PR Loop, and Staging Release
- [x] Run targeted tests for modified app/infra/release behavior.
- [x] Run `uv run prek run --all-files` and fix resulting issues.
- [x] Address bot review feedback about duplicate DB pools in unified runtime (reuse frontend pool in ingestion state init).
- [x] Fix staging Terraform apply failure caused by ingestion/MCP NEG replacement ordering (`resourceInUseByAnotherResource`) by collapsing LB path routing to frontend backend.
- [ ] Commit and push to current PR branch.
- [ ] Verify PR comments; resolve actionable feedback and respond.
- [ ] Verify CI checks are passing on PR head.
- [ ] Run `./infra/scripts/release.sh staging --image-tag "$(git rev-parse --short HEAD)"`.
- [ ] Verify staging health/smoke endpoints for frontend, ingestion upload path, MCP transport, enrichment worker.
- [ ] If any checks fail, fix-forward and repeat until green.

## Evidence Log
- [ ] `WP-1` implementation commit(s)
- [ ] `WP-2` implementation commit(s)
- [ ] `WP-3` implementation commit(s)
- [ ] `WP-5` follow-up commit(s): shared pool startup wiring + ingestion state ownership tests
- [ ] `WP-5` follow-up commit(s): LB module routing simplification to avoid NEG replacement conflict during staging apply
- [x] Validation command outputs captured in local run logs:
  - `uv run pytest tests/frontend/test_frontend_unified_runtime.py tests/frontend/test_frontend_routes_registry.py tests/deploy/test_mcp_release_wiring.py tests/deploy/test_docker_cleanup_labels.py`
  - `uv run pytest tests/ingestion/test_app_state.py tests/frontend/test_frontend_unified_runtime.py tests/frontend/test_frontend_routes_registry.py tests/deploy/test_mcp_release_wiring.py tests/deploy/test_docker_cleanup_labels.py`
  - `uv run prek run --all-files`
- [ ] Staging release summary updated (`infra/generated/staging/staging-release-latest.json`)

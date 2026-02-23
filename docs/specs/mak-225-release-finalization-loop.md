# MAK-224/225 Finalization: Review-Clean PR + Staging Release

## Title / Scope
Close remaining MAK-224 + MAK-225 work by resolving outstanding review findings, validating two-container runtime behavior, and completing a successful staging release on the latest PR head.

## Goals and Non-goals
### Goals
- Keep runtime consolidated to two app containers:
  - unified `frontend` (frontend + ingestion + MCP)
  - `enrichment-worker` (separate inference runtime profile)
- Keep model-service fully removed from active runtime/infra paths.
- Keep structured dedupe aligned with direct structured fields (title/date/venue/location/url), with no compile/search-blob dedupe dependency.
- Land a PR state with no unresolved actionable code review findings and green required checks.
- Complete staging release and smoke verification on the latest commit.

### Non-goals
- Re-introducing model-service or embedding dedupe fallback.
- Re-expanding runtime back to split ingestion/mcp services.
- Additional feature work outside MAK-224/225 stabilization.

## Assumptions and Constraints
- Supabase migration `20260223170000_drop_legacy_embedding_columns.sql` is already applied.
- Release workflow must use repo release scripts (`infra/scripts/release.sh`, `infra/scripts/tf.sh`).
- Legacy imperative deploy scripts remain deprecated but should stay internally consistent with unified topology.

## Research Summary
- Linear in-progress scope confirms two active issues:
  - `MAK-224`: model-service removal + structured dedupe
  - `MAK-225`: unified public runtime infra consolidation
- PR #64 currently has required checks passing but includes new unresolved Cursor findings in:
  - MCP venue_city fallback length safety
  - duplicated `_normalize_prefix` helper
  - frontend SA permissions in legacy setup script
  - duplicate log streaming when services alias to frontend

## Architecture and Approach
- Keep runtime behavior unchanged at endpoints; apply minimal hardening fixes for validation and ops scripts.
- Extract duplicated route-prefix logic into shared utility to remove drift.
- Normalize/truncate dedupe venue-city fallback to ingestion validator limits before upload handoff.
- Keep legacy scripts backward-compatible while making frontend role grants match unified production topology.

## Work Packages
### WP-1 Spec + Tracking
- [x] Create this spec and map remaining MAK-224/225 tasks.
- [x] Update checklist statuses as each package lands.

### WP-2 MCP Ingest Validation Hardening
- [x] Add bounded `venue_city` fallback helper for Stage0/draft location hint handoff.
- [x] Apply helper in both MCP ingest handler paths (`tool_handlers.py` + `tool_handlers_ingest.py`).
- [x] Add regression test covering long `location_hint` fallback truncation.
- [x] Verify MCP ingest unit suite is green.

### WP-3 Shared Runtime Utility Dedup
- [x] Extract route-prefix normalization into shared utility.
- [x] Switch frontend and ingestion runtime entrypoints to shared helper.
- [x] Add unit coverage for shared route-prefix normalization.
- [x] Verify affected frontend/ingestion/shared tests are green.

### WP-4 Infra Script Consistency
- [x] Update legacy `setup-service-accounts.sh` so `frontend-sa` receives storage/pubsub + enrichment invoker access expected by unified runtime.
- [x] Keep legacy ingestion SA path compatibility without making it primary.
- [x] Update `stream.sh` to dedupe aliased service streams (`frontend == ingestion == mcp`).
- [x] Add deploy script regression tests for new expectations.
- [x] Verify deploy-script test suite is green.

### WP-5 PR Review + CI Closure
- [x] Run targeted tests + hooks and fix any regressions.
- [ ] Commit and push fixes to PR branch.
- [ ] Reply to each new review comment (fixed vs no-change rationale).
- [ ] Recheck PR comments; confirm no new actionable findings remain.
- [ ] Confirm all required PR checks pass on latest head.

### WP-6 Staging Release Gate
- [ ] Run staging release on latest commit.
- [ ] Validate service inventory remains two runtime services (`staging-frontend`, `staging-enrichment-worker`).
- [ ] Run smoke checks:
  - [ ] `/`
  - [ ] `/api/v1/health`
  - [ ] `/ingestion/api/v1/health`
  - [ ] `/mcp/health`
  - [ ] `/mcp` transport POST
- [ ] Capture release outcome + evidence links/paths.

## Experiments / Trials
- First test run failed due fixture mismatch in new MCP regression test; fixed by scoping long `location_hint` override to the new test payload only.

## Validation
- `uv run pytest tests/mcp/unit/test_ingest_apply_handler.py tests/shared/test_route_prefix.py tests/frontend/test_frontend_unified_runtime.py tests/ingestion/test_ingestion_routes.py tests/deploy/test_mcp_release_wiring.py tests/deploy/test_docker_cleanup_labels.py tests/deploy/test_runtime_ops_scripts.py` (pass)
- `uv run prek run --all-files` (pass)

## Open Questions / Risks
- Legacy script updates reduce drift risk, but Terraform remains the source of truth for IAM/runtime.
- Staging release remains final confidence gate for LB/service-account/runtime consistency.

## Next Steps
1. Run targeted tests and hooks for WP-2/3/4.
2. Push fixes and close remaining review threads/comments.
3. Run staging release + smoke checks on latest head.

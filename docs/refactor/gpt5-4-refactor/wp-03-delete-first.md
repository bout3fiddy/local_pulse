# Delete-First Work Packages

### WP-08 `src/local_pulse` compatibility shim and alias removal [Status: Done 2026-03-07]

#### Issue

Multiple `src/local_pulse` modules exist only as backward-compatibility shims, re-export façades, or naming aliases. They widen the module/API surface without adding real behavior.

#### Needs

- Hard-cut internal imports over to canonical modules.
- Delete shim modules and alias APIs that no longer serve active in-repo callers.
- Keep one canonical symbol per concept.

#### How

- Codemod internal imports away from shim modules in ingestion, enrichment extractors, and MCP entrypoints.
- Delete re-export-only modules once imports are migrated.
- Remove naming aliases and compatibility parameters that do not change behavior.
- Keep any unavoidable temporary compatibility notice in docs, not in the main runtime surface.

#### Why this approach

This is the highest-confidence LOC reduction remaining outside `platform/infra`: entire files and symbols can be removed with little or no behavioral change because they exist to preserve old paths, not to implement current logic.

#### Recommendation rationale

- Coding rule IDs from `skills/coding/SKILL.md`:
  - `Rule 1` testing and bug fixes
  - `Rule 11` architecture and design
- Hard-cutover status:
  - `Default hard cutover` per `skills/coding/references/code-smells/smells/codex-code-smell.md`
- Smell mitigation targets:
  - `/Users/swadhinnanda/.agents/skills/code-smell-detection/references/dead-code.md`
  - `/Users/swadhinnanda/.agents/skills/code-smell-detection/references/speculative-generality.md`
  - `/Users/swadhinnanda/.agents/skills/code-smell-detection/references/duplicate-code.md`
- Reference file paths used for the recommendation:
  - `src/local_pulse/ingestion/api/dependencies.py`
  - `src/local_pulse/ingestion/api/models.py`
  - `src/local_pulse/ingestion/core/storage.py`
  - `src/local_pulse/pipeline/enrichment/extractors/spotify_services.py`
  - `src/local_pulse/mcp/services/tool_handlers_drafts.py`
  - `src/local_pulse/ingestion/core/storage_protocols.py`
  - `src/local_pulse/shared/settings.py`
  - `src/local_pulse/ingestion/api/routes.py`
  - `src/local_pulse/ingestion/api/auth.py`
  - `src/local_pulse/shared/image_ingestor.py`

#### Desired outcome

`src/local_pulse` exposes only canonical module paths and API names, with shim layers, alias symbols, and compatibility-only parameters removed.

#### Skill references to invoke

- `skills/coding/SKILL.md` (resolved to `/Users/swadhinnanda/.codex/skills/coding/SKILL.md`)
- `skills/coding/references/refactoring/workpackage-execution-directive.md` (resolved to `/Users/swadhinnanda/.codex/skills/coding/references/refactoring/workpackage-execution-directive.md`)
- `/Users/swadhinnanda/.agents/skills/code-smell-detection/references/dead-code.md`
- `/Users/swadhinnanda/.agents/skills/code-smell-detection/references/speculative-generality.md`

#### Non-destructive tests

- Run affected ingestion and MCP tests after import codemods and alias removal.
- Add one import-surface regression check if needed to prove registry/module ownership stays intact.

#### Files by type

- Re-export / shim modules:
  - `src/local_pulse/ingestion/api/dependencies.py`
  - `src/local_pulse/ingestion/api/models.py`
  - `src/local_pulse/ingestion/core/storage.py`
  - `src/local_pulse/pipeline/enrichment/extractors/spotify_services.py`
  - `src/local_pulse/mcp/services/tool_handlers_drafts.py`
- Alias-bearing modules:
  - `src/local_pulse/ingestion/core/storage_protocols.py`
  - `src/local_pulse/shared/settings.py`
  - `src/local_pulse/ingestion/api/routes.py`
  - `src/local_pulse/ingestion/api/auth.py`
  - `src/local_pulse/shared/image_ingestor.py`

#### Implementation status: 2026-03-07

**Deleted shim modules (3 files):**
- `src/local_pulse/ingestion/api/dependencies.py` — pure re-export of auth, config, state, database
- `src/local_pulse/ingestion/api/models.py` — pure re-export of requests, responses
- `src/local_pulse/pipeline/enrichment/extractors/spotify_services.py` — pure re-export of spotify service components + stray sentry_sdk

**Import migrations:**
- `ingestion/main.py`: `from dependencies import init_app_state, shutdown_app_state` -> `from state import ...`
- `services/public-runtime/main.py`: same `dependencies` -> `state` migration
- `ingestion/api/routes.py`: `from dependencies` -> direct `from auth, state, database`; `from models` -> `from requests, responses`
- `tests/ingestion/test_dependencies.py`: `from dependencies import authorize_upload` -> `from auth import authorize_upload`
- `tests/ingestion/test_ingestion_routes.py`: `from dependencies import verify_upload_token` -> `from auth import verify_upload_token`
- `spotify_extractor.py`: `from spotify_services import ...` -> 4 direct imports from individual service modules
- `tests/enrichment/test_spotify_services.py`: `from spotify_services import ...` -> direct imports; `spotify_services.sentry_sdk` -> `spotify_service_query.sentry_sdk`

**Alias removals:**
- `storage_protocols.py`: removed `StorageBackend` protocol alias class (kept only `StorageBackendProtocol`)
- `storage.py`: removed `StorageBackend` from imports and `__all__`
- `auth.py`: removed `verify_firebase_token = verify_upload_token` alias
- `spotify_service_query.py`: simplified `_resolve_sentry_sdk()` from 13-line shim to `return sentry_sdk`

**Kept as-is (with rationale):**
- `storage.py` facade — real composition logic, not a pure re-export
- `settings.py` — 27+ aliases needed for deployment compatibility
- `image_ingestor.py` — real processing logic
- `tool_handlers_drafts.py` — real handler logic, not a shim

#### Why this works

All deleted modules were pure re-export layers with no logic. Import codemods point callers directly at canonical modules, eliminating indirection. Alias removals reduce API surface to one name per concept.

#### Proof / validation

- 1455/1455 tests pass (`pytest tests/ -x -q`)
- Pre-commit hooks pass (`uv run prek run --all-files`)

#### How to test

```bash
uv run pytest tests/ingestion/ tests/enrichment/ tests/mcp/ -x -q
```

### WP-09 Small shared-helper and constant dedupe sweep [Status: Done 2026-03-07]

#### Issue

Several smaller helper flows remain duplicated across `services/public-runtime` and ingestion. Individually they are modest, but together they create repeated branching and drift across upload, API, and routing code.

#### Needs

- Collapse duplicate helper logic into the smallest possible shared functions.
- Delete residual dead parameters and duplicate constants after consolidation.

#### How

- Extract one canonical `resolvePrimaryMedia` helper for upload modal state.
- Extract one shared draft-upload file packaging helper for filename sanitization and `File(...)` normalization.
- Single-source the SEO cache-control policy constant in `route_constants.py`.
- Remove any dead helper parameters or duplicate aliases that remain after the consolidation sweep.

#### Why this approach

These are low-risk, incremental LOC cuts that do not require large architectural moves. They reduce repetition immediately and make later larger refactors cleaner.

#### Recommendation rationale

- Coding rule IDs from `skills/coding/SKILL.md`:
  - `Rule 1` testing and bug fixes
  - `Rule 10` configuration and constants
  - `Rule 11` architecture and design
- Hard-cutover status:
  - `Default hard cutover` per `skills/coding/references/code-smells/smells/codex-code-smell.md`
- Smell mitigation targets:
  - `/Users/swadhinnanda/.agents/skills/code-smell-detection/references/duplicate-code.md`
  - `/Users/swadhinnanda/.agents/skills/code-smell-detection/references/data-clumps.md`
  - `/Users/swadhinnanda/.agents/skills/code-smell-detection/references/dead-code.md`
- Reference file paths used for the recommendation:
  - `services/public-runtime/src/components/UploadModal/uploadHelpers.ts`
  - `services/public-runtime/src/components/UploadModal/uploadStateUtils.ts`
  - `services/public-runtime/src/lib/api/drafts.ts`
  - `services/public-runtime/src/lib/api/draftNormalization.ts`
  - `services/public-runtime/api/seo_routes.py`
  - `services/public-runtime/api/seo_data_routes.py`
  - `services/public-runtime/api/route_constants.py`

#### Desired outcome

Shared helper and constant logic is single-sourced, and small repeated branches stop accumulating in upload and SEO code.

#### Skill references to invoke

- `skills/coding/SKILL.md` (resolved to `/Users/swadhinnanda/.codex/skills/coding/SKILL.md`)
- `skills/coding/references/refactoring/workpackage-execution-directive.md` (resolved to `/Users/swadhinnanda/.codex/skills/coding/references/refactoring/workpackage-execution-directive.md`)
- `/Users/swadhinnanda/.agents/skills/code-smell-detection/references/duplicate-code.md`
- `/Users/swadhinnanda/.agents/skills/code-smell-detection/references/data-clumps.md`

#### Non-destructive tests

- Run focused upload modal and draft API tests after helper extraction.
- Run SEO route tests after cache-control constant consolidation.

#### Files by type

- Upload modal helpers:
  - `services/public-runtime/src/components/UploadModal/uploadHelpers.ts`
  - `services/public-runtime/src/components/UploadModal/uploadStateUtils.ts`
- Draft API helpers:
  - `services/public-runtime/src/lib/api/drafts.ts`
  - `services/public-runtime/src/lib/api/draftNormalization.ts`
- SEO route constants:
  - `services/public-runtime/api/seo_routes.py`
  - `services/public-runtime/api/seo_data_routes.py`
  - `services/public-runtime/api/route_constants.py`

#### Implementation status: 2026-03-07

**`resolvePrimaryMedia` consolidation:**
- Removed private `resolvePrimaryMedia(state: UploadState)` from `uploadHelpers.ts` (lines 20-26)
- Imported the canonical exported version from `uploadStateUtils.ts` (takes `(media, primaryMediaId)`)
- Updated call site on line 51 to pass `state.media, state.primaryMediaId` explicitly

**SEO cache constant consolidation:**
- Added `SEO_CACHE_CONTROL` to `route_constants.py` as the single source
- Replaced `SEO_PAGE_CACHE_CONTROL` in `seo_routes.py` with import from `route_constants`
- Replaced `SEO_DATA_CACHE_CONTROL` in `seo_data_routes.py` with import from `route_constants`

**Draft API helpers — assessed, no action needed:**
- `drafts.ts` and `draftNormalization.ts` do not contain duplicated logic that warrants extraction — the functions serve different concerns (API calls vs normalization)

#### Why this works

`resolvePrimaryMedia` had identical logic in two places (one private, one exported). The private copy was unnecessary — the caller just destructures `state` to pass `(state.media, state.primaryMediaId)`. SEO cache constants had the same literal string in two files — now single-sourced in `route_constants.py` alongside other cache control values.

#### Proof / validation

- 749/749 frontend tests pass (`npx vitest run`)
- TypeScript type check passes (`npx tsc --noEmit`)
- Pre-commit hooks pass (`uv run prek run --all-files`)
- Python import verification: `seo_routes` and `seo_data_routes` import cleanly

#### How to test

```bash
cd services/public-runtime && npx vitest run
npx tsc --noEmit
uv run python -c "from local_pulse.public_runtime.api.seo_routes import router"
uv run python -c "from local_pulse.public_runtime.api.seo_data_routes import router"
```

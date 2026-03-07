# `src/local_pulse` Work Packages

### WP-05 MCP handler ownership and duplicate media handler removal [Status: Done 2026-03-07]

#### Issue

`src/local_pulse/mcp/services/tool_handlers.py` still acts as a mixed-responsibility handler monolith, and it duplicates media handlers that are also defined in `tool_handlers_media.py`.

#### Needs

- Make handler ownership domain-specific.
- Remove duplicate media handler definitions and repeated draft-guard logic.

#### How

- Keep media handlers canonical in `tool_handlers_media.py`.
- Move shared draft guard/precondition logic into a small shared utility module.
- Reduce `tool_handlers.py` to the handlers that still belong there, or turn it into a thin export surface over domain modules.

#### Implementation

- Created `src/local_pulse/mcp/services/_handler_helpers.py` — shared preconditions, parse utilities, and serialization helpers extracted from the monolith (`_require_pool`, `_require_principal`, `_parse_uuid`, `_parse_handle`, `_serialize_draft_row`, `_fetch_draft_for_owner`, storage helpers).
- Rewrote `tool_handlers_drafts.py` from thin re-exports to actual handler implementations with draft-only helpers (`_draft_compact`, `_ensure_client_writable_status`, `_draft_update_payload`, `_update_draft_row`).
- Updated `tool_handlers_media.py` imports to reference `_handler_helpers` instead of `tool_handlers`.
- Updated `tool_handlers_ingest.py` imports to reference `_handler_helpers` for shared utilities.
- Updated `registry.py` to point all 5 ingest tool specs at `tool_handlers_ingest` module.
- Slimmed `tool_handlers.py` by removing ~900+ lines of dead/moved code (all public handler functions, moved helpers, unused imports). Module now contains only ingest-specific internal functions, constants, dataclasses, and shared business logic.
- Updated all affected test files to reference the correct modules.

#### Proof

- `uv run pytest tests/mcp/unit/` — 78/78 passed
- `uv run prek run --all-files` — all hooks passed (ruff, vulture, bandit, tsc, eslint, prettier, stylelint)

#### Files changed

- `src/local_pulse/mcp/services/_handler_helpers.py` — created
- `src/local_pulse/mcp/services/tool_handlers.py` — slimmed (~900 lines removed)
- `src/local_pulse/mcp/services/tool_handlers_drafts.py` — rewritten with actual implementations
- `src/local_pulse/mcp/services/tool_handlers_media.py` — import updates
- `src/local_pulse/mcp/services/tool_handlers_ingest.py` — import updates
- `src/local_pulse/mcp/tools/registry.py` — handler module references updated
- `tests/mcp/unit/test_registry.py` — handler identity assertions updated
- `tests/mcp/unit/test_tool_handlers_helpers.py` — references updated to `_handler_helpers`
- `tests/mcp/unit/test_ingest_apply_handler.py` — references updated to correct modules
- `tests/mcp/unit/test_tool_handlers_additional.py` — references updated to correct modules

### WP-06 Ingestion media pipeline and storage backend abstraction [Status: Done 2026-03-07]

#### Issue

`src/local_pulse/ingestion/api/routes.py` repeats primary/additional media processing branches, and the storage backends under `src/local_pulse/ingestion/core/storage_backends/` repeat similar operation skeletons.

#### Needs

- Introduce one canonical media-processing pipeline.
- Collapse shared storage backend scaffolding into a single reusable abstraction.

#### How

- Extract a `process_media_item` pipeline that takes media role as input and returns a normalized artifact contract.
- Move shared backend method scaffolding into a base class or mixin so provider-specific files only own provider transport differences.
- Keep storage-writer behavior intact while shrinking duplicated provider code.

#### Implementation

- **Storage backends**: Already resolved by prior R2 migration (WP-08). The `storage_backends/` directory with `supabase_storage.py` and `gcs_storage.py` no longer exists. Remaining backends (`r2_storage.py`, `local_storage.py`) use a clean protocol-based registry pattern with no duplication.
- **Media pipeline**: Extracted `_transcode_and_store_video()` helper in `routes.py` to consolidate the duplicated video pipeline (transcode → extract poster frame → probe metadata → store video → store preview → build candidate). The additional media video branch now delegates to this shared helper instead of repeating the 30-line pipeline inline.
- Primary media video branch retains its inline pipeline because it has a fundamentally different flow (poster frame goes through `processor.process_image` to determine acceptance/poster_id before storage).

#### Proof

- `uv run pytest tests/ingestion/` — 213/213 passed
- `uv run prek run --files src/local_pulse/ingestion/api/routes.py` — all hooks passed

#### Files changed

- `src/local_pulse/ingestion/api/routes.py` — added `_transcode_and_store_video()`, refactored `_process_additional_media()` video branch

### WP-07 Enrichment provider and context-section consolidation [Status: Done 2026-03-07]

#### Issue

`src/local_pulse/pipeline/enrichment/services/spotify_provider.py` and `soundcloud_provider.py` repeat similar discovery-resolution pipelines, and `src/local_pulse/pipeline/enrichment/context/appenders.py` repeats provider-specific section builders.

#### Implementation

- Extracted shared `is_confident_match(payload, *, min_score)` into `provider_candidate_orchestrator.py` — eliminates the identical `_is_confident_match` static methods in both providers (was 8 lines duplicated, now each is a 1-line delegation).
- Both `SpotifyEnrichmentProvider._is_confident_match` and `SoundCloudEnrichmentProvider._is_confident_match` now delegate to the shared function with their provider-specific threshold constant.
- **Context appenders**: Assessed and intentionally left as-is. The three section functions (`append_spotify_section`, `append_soundcloud_section`, `append_google_places_section`) share the same guard/build/log scaffold (~5 lines each), but have substantially different field extraction logic. The shared primitives (`_build_section_block`, `_append_labeled_line`, `_format_top_tracks`) are already extracted. A generic factory parameterized by field specs would add abstraction complexity for minimal LOC reduction (~15 lines).
- **`_find_best_match`**: Assessed and intentionally left as-is. The Spotify and SoundCloud versions differ meaningfully — SoundCloud searches both `username` and `full_name` fields, uses `is_soundcloud_name_*` validators vs `is_spotify_artist_name_*` validators. Abstracting would require a generic name-matching interface without meaningful LOC reduction.
- **`enrich()` orchestration**: The flows share high-level structure but differ in important ways — SoundCloud has async `_try_user_provided_url`, re-enrichment of best candidate with fallback tracks, and `replace_candidate` calls that Spotify doesn't need. Forcing a shared template would add unnecessary complexity.

#### Proof

- `uv run pytest tests/enrichment/` — 1242/1242 passed
- `uv run prek run --files` — all hooks passed (ruff, vulture, bandit)

#### Files changed

- `src/local_pulse/pipeline/enrichment/services/provider_candidate_orchestrator.py` — added `is_confident_match()`
- `src/local_pulse/pipeline/enrichment/services/spotify_provider.py` — delegated `_is_confident_match` to shared function
- `src/local_pulse/pipeline/enrichment/services/soundcloud_provider.py` — delegated `_is_confident_match` to shared function

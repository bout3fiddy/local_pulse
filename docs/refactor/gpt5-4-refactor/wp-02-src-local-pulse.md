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

### WP-06 Ingestion media pipeline and storage backend abstraction [Status: Todo]

#### Issue

`src/local_pulse/ingestion/api/routes.py` repeats primary/additional media processing branches, and the storage backends under `src/local_pulse/ingestion/core/storage_backends/` repeat similar operation skeletons.

#### Needs

- Introduce one canonical media-processing pipeline.
- Collapse shared storage backend scaffolding into a single reusable abstraction.

#### How

- Extract a `process_media_item` pipeline that takes media role as input and returns a normalized artifact contract.
- Move shared backend method scaffolding into a base class or mixin so provider-specific files only own provider transport differences.
- Keep storage-writer behavior intact while shrinking duplicated provider code.

#### Why this approach

These two duplications are adjacent in the same persistence path. Solving them together creates one canonical media artifact contract from ingestion through storage persistence.

#### Recommendation rationale

- Coding rule IDs from `skills/coding/SKILL.md`:
  - `Rule 1` testing and bug fixes
  - `Rule 11` architecture and design
- Hard-cutover status:
  - `Default hard cutover` per `skills/coding/references/code-smells/smells/codex-code-smell.md`
- Smell mitigation targets:
  - `/Users/swadhinnanda/.agents/skills/code-smell-detection/references/duplicate-code.md`
  - `/Users/swadhinnanda/.agents/skills/code-smell-detection/references/long-method.md`
- Reference file paths used for the recommendation:
  - `src/local_pulse/ingestion/api/routes.py`
  - `src/local_pulse/ingestion/core/storage_backends/supabase_storage.py`
  - `src/local_pulse/ingestion/core/storage_backends/gcs_storage.py`
  - `src/local_pulse/ingestion/core/storage_backends/local_storage.py`
  - `src/local_pulse/ingestion/core/storage_writer.py`
  - `src/local_pulse/ingestion/core/storage_utils.py`

#### Desired outcome

There is one shared media-processing path per artifact role and one shared storage backend scaffold per operation family.

#### Skill references to invoke

- `skills/coding/SKILL.md` (resolved to `/Users/swadhinnanda/.codex/skills/coding/SKILL.md`)
- `skills/coding/references/refactoring/workpackage-execution-directive.md` (resolved to `/Users/swadhinnanda/.codex/skills/coding/references/refactoring/workpackage-execution-directive.md`)
- `/Users/swadhinnanda/.agents/skills/code-smell-detection/references/duplicate-code.md`
- `/Users/swadhinnanda/.agents/skills/code-smell-detection/references/long-method.md`

#### Non-destructive tests

- Run `uv run pytest tests/ingestion/test_ingestion_routes.py`.
- Run `uv run pytest tests/ingestion/test_publish_gating_backend.py`.
- Add focused storage backend parity tests before deleting duplicated provider scaffolding.

#### Files by type

- Ingestion API:
  - `src/local_pulse/ingestion/api/routes.py`
- Storage backends:
  - `src/local_pulse/ingestion/core/storage_backends/supabase_storage.py`
  - `src/local_pulse/ingestion/core/storage_backends/gcs_storage.py`
  - `src/local_pulse/ingestion/core/storage_backends/local_storage.py`
- Shared storage/persistence:
  - `src/local_pulse/ingestion/core/storage_writer.py`
  - `src/local_pulse/ingestion/core/storage_utils.py`

### WP-07 Enrichment provider and context-section consolidation [Status: Todo]

#### Issue

`src/local_pulse/pipeline/enrichment/services/spotify_provider.py` and `soundcloud_provider.py` repeat similar discovery-resolution pipelines, and `src/local_pulse/pipeline/enrichment/context/appenders.py` repeats provider-specific section builders.

#### Needs

- Replace provider-specific copy/paste orchestration with a provider-agnostic template.
- Keep provider-specific API and scoring logic isolated to small overrides.

#### How

- Introduce a provider base/resolver template that owns normalize -> resolve -> search -> score -> build-output orchestration.
- Replace duplicated context section appenders with a single shared helper plus small provider field maps.
- Migrate one provider first, then the second, then delete the old mirrored paths.

#### Why this approach

New enrichment providers will otherwise keep copying an orchestration pipeline that is already mostly shared. Centralizing the template reduces future LOC growth as well as current duplication.

#### Recommendation rationale

- Coding rule IDs from `skills/coding/SKILL.md`:
  - `Rule 1` testing and bug fixes
  - `Rule 11` architecture and design
- Hard-cutover status:
  - `Default hard cutover` per `skills/coding/references/code-smells/smells/codex-code-smell.md`
- Smell mitigation targets:
  - `/Users/swadhinnanda/.agents/skills/code-smell-detection/references/duplicate-code.md`
  - `/Users/swadhinnanda/.agents/skills/code-smell-detection/references/long-method.md`
- Reference file paths used for the recommendation:
  - `src/local_pulse/pipeline/enrichment/services/spotify_provider.py`
  - `src/local_pulse/pipeline/enrichment/services/soundcloud_provider.py`
  - `src/local_pulse/pipeline/enrichment/context/appenders.py`

#### Desired outcome

Music-provider enrichment shares one orchestration template and one context-section builder pattern.

#### Skill references to invoke

- `skills/coding/SKILL.md` (resolved to `/Users/swadhinnanda/.codex/skills/coding/SKILL.md`)
- `skills/coding/references/refactoring/workpackage-execution-directive.md` (resolved to `/Users/swadhinnanda/.codex/skills/coding/references/refactoring/workpackage-execution-directive.md`)
- `/Users/swadhinnanda/.agents/skills/code-smell-detection/references/duplicate-code.md`
- `/Users/swadhinnanda/.agents/skills/code-smell-detection/references/long-method.md`

#### Non-destructive tests

- Add provider-parity tests covering normalized output for the same representative artist/event inputs.
- Run the affected enrichment test subset after migrating each provider.

#### Files by type

- Provider services:
  - `src/local_pulse/pipeline/enrichment/services/spotify_provider.py`
  - `src/local_pulse/pipeline/enrichment/services/soundcloud_provider.py`
- Context assembly:
  - `src/local_pulse/pipeline/enrichment/context/appenders.py`

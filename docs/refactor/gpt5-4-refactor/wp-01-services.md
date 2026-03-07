# Services Work Packages

### WP-01 Public runtime API route orchestration consolidation [Status: Done 2026-03-07]

#### Issue

`services/public-runtime/api/draft_routes.py` and `services/public-runtime/api/event_routes.py` repeat endpoint preambles for db access, auth/user context, timed response shaping, and error/cleanup handling.

#### Needs

- Collapse repeated route scaffolding into shared helpers without changing endpoint contracts.
- Reduce the amount of setup code each handler owns directly.

#### How

- Extract a shared route orchestration module for db pool checks, auth/user lookup, timed JSON envelope creation, and standardized exception shaping.
- Convert the smallest pair of endpoints first to prove the helper surface.
- Backfill focused route tests before deleting the duplicated preambles.

#### Why this approach

The repeated code is infrastructure, not endpoint-specific behavior. Centralizing that infrastructure removes the largest source of repeated LOC in `services/public-runtime/api` and shrinks future endpoint changes to business logic only.

#### Recommendation rationale

- Coding rule IDs from `skills/coding/SKILL.md`:
  - `Rule 1` testing and bug fixes
  - `Rule 11` architecture and design
- Hard-cutover status:
  - `Default hard cutover` per `skills/coding/references/code-smells/smells/codex-code-smell.md`
- Smell mitigation targets:
  - `/Users/swadhinnanda/.agents/skills/code-smell-detection/references/duplicate-code.md`
  - `/Users/swadhinnanda/.agents/skills/code-smell-detection/references/long-method.md`
  - `/Users/swadhinnanda/.agents/skills/code-smell-detection/references/shotgun-surgery.md`
- Reference file paths used for the recommendation:
  - `services/public-runtime/api/draft_routes.py`
  - `services/public-runtime/api/event_routes.py`

#### Implementation status (2026-03-07)

**Created** `services/public-runtime/api/_route_helpers.py` with shared orchestration helpers:
- `require_db_pool()` — replaces 14 inline `if not db.pool` checks across `draft_routes.py` (11) and `mcp_token_routes.py` (3)
- `require_user_email()` / `require_user_id()` — extracted from `draft_routes.py`
- `run_timed_json_route()` — extracted from `event_routes.py`
- `json_with_cache()` — extracted from `event_routes.py`

**Refactored** `draft_routes.py`:
- Replaced all inline db-pool checks and user-auth extraction with shared helpers
- Deleted 8 thin wrapper/shim functions (lines 130–170) that forwarded to `draft_service` — callers now import directly from the canonical service module

**Refactored** `event_routes.py`:
- Replaced local `_run_timed_json_route` and `_json_with_cache` definitions with shared imports
- Removed unused imports (`Awaitable`, `Callable`, `TypeVar`, perf_logging)

**Refactored** `mcp_token_routes.py`:
- Replaced 3 inline db-pool checks with `require_db_pool()`

**Updated tests**:
- `test_frontend_drafts_routes.py` — updated imports from thin wrappers to canonical service functions
- Added `test_route_helpers.py` — 10 focused tests covering all shared helper behaviors

#### Why this works

All route setup/guard/orchestration code now lives in one module (`_route_helpers.py`). Route files are reduced to endpoint declarations + business logic. The shared helpers are tested independently, and existing route tests pass without mock-location changes because all modules reference the same `db` object instance.

#### Proof / validation

77/77 tests pass: `uv run pytest tests/frontend/test_route_helpers.py tests/frontend/test_frontend_event_routes.py tests/frontend/test_frontend_drafts_routes.py`

#### Desired outcome

API route files become thin endpoint declarations that delegate setup, guard, and response orchestration to a shared helper layer.

#### Skill references to invoke

- `skills/coding/SKILL.md` (resolved to `/Users/swadhinnanda/.codex/skills/coding/SKILL.md`)
- `skills/coding/references/refactoring/workpackage-execution-directive.md` (resolved to `/Users/swadhinnanda/.codex/skills/coding/references/refactoring/workpackage-execution-directive.md`)
- `/Users/swadhinnanda/.agents/skills/code-smell-detection/references/duplicate-code.md`
- `/Users/swadhinnanda/.agents/skills/code-smell-detection/references/shotgun-surgery.md`

#### Non-destructive tests

- Add focused tests for shared route wrappers covering auth/db/error envelope behavior before removing duplicated scaffolding.
- Run `cd services/public-runtime && bun run test:coverage`.

#### Files by type

- Python API routes:
  - `services/public-runtime/api/draft_routes.py`
  - `services/public-runtime/api/event_routes.py`
- Candidate shared helper:
  - `services/public-runtime/api/_route_helpers.py`

### WP-02 SEO event route unification [Status: Done 2026-03-07]

#### Issue

`services/seo-site/src/routes/events/e/[eventSlug].tsx` and `services/seo-site/src/routes/events/[citySlug]/e/[eventSlug].tsx` implement near-identical event page bootstrap logic and differ only in city context handling.

#### Needs

- Replace duplicated route bootstrapping with one canonical loader/composition path.
- Preserve existing route shapes and SEO behavior.

#### How

- Extract a shared route helper for payload loading, preload/createAsync flow, fallback rendering, and common error handling.
- Keep city handling as a small parameterized input rather than a second route implementation.
- Add focused tests around the shared route helper and both route entrypoints.

#### Why this approach

The two files already express the same route contract. A shared loader removes duplicated logic without changing the external route map.

#### Recommendation rationale

- Coding rule IDs from `skills/coding/SKILL.md`:
  - `Rule 1` testing and bug fixes
  - `Rule 11` architecture and design
- Hard-cutover status:
  - `Default hard cutover` per `skills/coding/references/code-smells/smells/codex-code-smell.md`
- Smell mitigation targets:
  - `/Users/swadhinnanda/.agents/skills/code-smell-detection/references/duplicate-code.md`
- Reference file paths used for the recommendation:
  - `services/seo-site/src/routes/events/e/[eventSlug].tsx`
  - `services/seo-site/src/routes/events/[citySlug]/e/[eventSlug].tsx`

#### Implementation status (2026-03-07)

**Created** `services/seo-site/src/routes/events/_eventPageRoute.tsx` with:
- `loadEventPayload(eventSlug, requestPath, citySlug?)` — shared payload loading + canonical redirect logic
- `EventPageContent` — shared SolidJS component handling `createAsync` + `Show`/fallback rendering

**Refactored** both route files to thin adapters:
- `e/[eventSlug].tsx` — 13 lines (was 41), delegates to shared helpers
- `[citySlug]/e/[eventSlug].tsx` — 17 lines (was 48), delegates with `citySlug` param

#### Why this works

The two routes expressed the same load → redirect → render pipeline with city as the only parameterized difference. The shared module owns that pipeline once, and both routes reduce to param extraction + delegation.

#### Proof / validation

- `bun run typecheck` — no type errors
- `bun test` — 11/11 tests pass across 3 test files

#### Desired outcome

There is one reusable event-page bootstrap path in `services/seo-site`, and both routes become thin adapters over it.

#### Skill references to invoke

- `skills/coding/SKILL.md` (resolved to `/Users/swadhinnanda/.codex/skills/coding/SKILL.md`)
- `skills/coding/references/refactoring/workpackage-execution-directive.md` (resolved to `/Users/swadhinnanda/.codex/skills/coding/references/refactoring/workpackage-execution-directive.md`)
- `/Users/swadhinnanda/.agents/skills/code-smell-detection/references/duplicate-code.md`

#### Non-destructive tests

- Add route-helper tests that exercise city and non-city variants against the same expected payload/render path.
- Run the package-local SEO-site test command after the helper extraction is in place.

#### Files by type

- Solid route modules:
  - `services/seo-site/src/routes/events/e/[eventSlug].tsx`
  - `services/seo-site/src/routes/events/[citySlug]/e/[eventSlug].tsx`
- Shared helper:
  - `services/seo-site/src/routes/events/_eventPageRoute.tsx`

### WP-03 Canonical event payload normalization layer [Status: Done 2026-03-07]

#### Issue

`services/public-runtime/utils/event_slug_matcher.py` and `services/public-runtime/serializers/event_detail.py` use repeated field fallback chains (`new_field or legacy_field`) instead of consuming one canonical event payload shape.

#### Needs

- Normalize event payloads once.
- Remove downstream schema compatibility probing from serializers and matchers.

#### How

- Introduce a normalization module that converts legacy payload variants into one canonical in-memory shape at the boundary.
- Move field alias resolution into that module.
- Replace downstream `or`-chains with direct canonical field reads.

#### Why this approach

Field fallback chains spread schema migration burden through unrelated modules. A single normalizer keeps migration logic in one place and removes duplicated conditional reads downstream.

#### Recommendation rationale

- Coding rule IDs from `skills/coding/SKILL.md`:
  - `Rule 10` configuration and constants
  - `Rule 11` architecture and design
- Hard-cutover status:
  - `Default hard cutover` per `skills/coding/references/code-smells/smells/codex-code-smell.md`
- Smell mitigation targets:
  - `/Users/swadhinnanda/.agents/skills/code-smell-detection/references/feature-envy.md`
  - `/Users/swadhinnanda/.agents/skills/code-smell-detection/references/duplicate-code.md`
  - `/Users/swadhinnanda/.agents/skills/code-smell-detection/references/primitive-obsession.md`
- Reference file paths used for the recommendation:
  - `services/public-runtime/utils/event_slug_matcher.py`
  - `services/public-runtime/serializers/event_detail.py`

#### Implementation status (2026-03-07)

**Created** `services/public-runtime/serializers/event_payload_normalizer.py` with three normalizers:
- `normalize_google_places()` — canonicalizes `addressComponents`/`address_components`, `longText`/`longName`/`long_name`, `formattedAddress`/`address` into single canonical field names
- `normalize_search_blob_pricing()` — resolves `pricing`/`price` alias to one value
- `normalize_spotify_fields()` — flattens nested dict variants (`top_tracks.tracks`, `albums.items`, `followers.total`) into flat canonical shapes

**Refactored** `event_slug_matcher.py`:
- Replaced dual `addressComponents`/`address_components` loop + triple `longText`/`longName`/`long_name` or-chain with single normalized read

**Refactored** `event_detail.py`:
- Replaced inline Spotify field probing with `normalize_spotify_fields()`
- Replaced `price`/`pricing` or-chain with `normalize_search_blob_pricing()`

#### Why this works

Schema compatibility logic now lives in one module. Downstream consumers read canonical field names without knowing about legacy variants. The normalizer is side-effect-free and returns new dicts, so callers don't mutate shared state.

#### Proof / validation

33/33 tests pass: `uv run pytest tests/frontend/test_frontend_event_detail_serializer.py tests/frontend/test_slug_service.py`

#### Desired outcome

Runtime code reads one canonical event shape, and schema compatibility logic exists in a single normalization module only.

#### Skill references to invoke

- `skills/coding/SKILL.md` (resolved to `/Users/swadhinnanda/.codex/skills/coding/SKILL.md`)
- `skills/coding/references/code-smells/smells/codex-code-smell.md` (resolved to `/Users/swadhinnanda/.codex/skills/coding/references/code-smells/smells/codex-code-smell.md`)
- `/Users/swadhinnanda/.agents/skills/code-smell-detection/references/duplicate-code.md`
- `/Users/swadhinnanda/.agents/skills/code-smell-detection/references/feature-envy.md`

#### Non-destructive tests

- Add normalization tests for known alias groups before deleting downstream fallbacks.
- Add serializer and slug-matcher regression coverage against the canonicalized payload shape.

#### Files by type

- Python serializers/utilities:
  - `services/public-runtime/utils/event_slug_matcher.py`
  - `services/public-runtime/serializers/event_detail.py`
- Candidate shared normalizer:
  - `services/public-runtime/serializers/event_payload_normalizer.py`

### WP-04 Compatibility surface cleanup for public-runtime and SEO [Status: Done 2026-03-07]

#### Issue

`services/public-runtime/src/lib/toast/notify.ts`, compatibility-only portions of `services/public-runtime/src/lib/toast/variants.ts`, `services/public-runtime/src/stores/toast.ts`, and legacy alias/redirect surfaces in `services/public-runtime/api/seo_routes.py` widen the supported surface without adding product value.

#### Needs

- Confirm whether the remaining compatibility surfaces still have live callers or traffic.
- Delete dead toast wrapper, variant, and store compatibility code rather than preserving it as a silent bridge.
- Delete or quarantine remaining SEO compatibility routes behind one explicit and temporary compatibility boundary only if traffic requires it.

#### How

- Inventory in-repo callers for `notify.ts` and `toast.ts` compatibility exports.
- Trim unused variant-conversion helpers from `variants.ts` so only active toast mappings remain.
- Check traffic/usage assumptions for legacy SEO alias routes.
- Remove dead surfaces outright; if any must remain temporarily, isolate them in a single compatibility module with an expiration note.

#### Why this approach

Compatibility-only surfaces expand maintenance burden while obscuring the canonical path. This work package keeps the cleanup explicit and bounded so the dead code can be deleted instead of silently persisting.

#### Recommendation rationale

- Coding rule IDs from `skills/coding/SKILL.md`:
  - `Rule 1` testing and bug fixes
  - `Rule 11` architecture and design
- Hard-cutover status:
  - `Default hard cutover` per `skills/coding/references/code-smells/smells/codex-code-smell.md`
- Smell mitigation targets:
  - `/Users/swadhinnanda/.agents/skills/code-smell-detection/references/dead-code.md`
  - `/Users/swadhinnanda/.agents/skills/code-smell-detection/references/duplicate-code.md`
- Reference file paths used for the recommendation:
- `services/public-runtime/src/lib/toast/notify.ts`
- `services/public-runtime/src/lib/toast/variants.ts`
- `services/public-runtime/src/stores/toast.ts`
- `services/public-runtime/api/seo_routes.py`

#### Implementation status (2026-03-07)

**Deleted** `services/public-runtime/src/lib/toast/notify.ts` — zero in-repo callers, entire module removed.

**Cleaned** `services/public-runtime/src/stores/toast.ts`:
- Removed `removeToast`, `clearToasts`, `useToasts` (no-op legacy facades)
- Removed `showWarning` (zero production callers)
- Removed related types (`Toast` interface, `Accessor` import)

**Cleaned** `services/public-runtime/src/lib/toast/variants.ts`:
- Removed 5 dead exports: `isToastType`, `variantFromToastType`, `toStoreToastType`, `toToastDataVariant`, `resolveToastVariantMeta`
- Removed unused `ToastTone` type
- Simplified `ToastVariantMeta` to only `solidVariant` (the one field still consumed)
- Kept `normalizeToastVariant` (used internally by `toSolidToastVariant`)

**Cleaned** `services/public-runtime/src/test-utils/mockToast.ts`:
- Removed mock functions for deleted exports (`showWarning`, `removeToast`, `useToasts`, `setMockToasts`)

**Cleaned** `services/public-runtime/src/stores/toast.test.ts`:
- Removed test cases for deleted exports

**Removed SEO compatibility redirects** from `seo_routes.py`:
- `/sitemap-index.xml` (307 redirect to `/sitemap.xml`)
- `/sitemaps/events-{shard}.xml` (307 redirect to `/sitemap.xml`)

#### Why this works

All removed toast code had zero production callers. The `notify.ts` module was never imported. The no-op facades (`removeToast`, `clearToasts`, `useToasts`) existed only to prevent runtime errors from old call sites that have since been migrated. The SEO redirects were temporary (307) and referenced no-longer-used URL patterns.

#### Proof / validation

- Frontend: 120 test files, 749/749 tests pass (`bun run test:coverage`)
- toast.ts coverage: 100%

#### Desired outcome

Only canonical public-runtime toast and SEO route surfaces remain in primary modules.

#### Skill references to invoke

- `skills/coding/SKILL.md` (resolved to `/Users/swadhinnanda/.codex/skills/coding/SKILL.md`)
- `skills/coding/references/code-smells/smells/codex-code-smell.md` (resolved to `/Users/swadhinnanda/.codex/skills/coding/references/code-smells/smells/codex-code-smell.md`)
- `/Users/swadhinnanda/.agents/skills/code-smell-detection/references/dead-code.md`
- `/Users/swadhinnanda/.agents/skills/code-smell-detection/references/duplicate-code.md`

#### Non-destructive tests

- Confirm zero in-repo callers for removed toast compatibility exports before deletion.
- Smoke-test canonical SEO routes and sitemap endpoints after removing legacy aliases.

#### Files by type

- TypeScript compatibility layer:
  - `services/public-runtime/src/lib/toast/notify.ts`
  - `services/public-runtime/src/lib/toast/variants.ts`
  - `services/public-runtime/src/stores/toast.ts`
- Python SEO routes:
  - `services/public-runtime/api/seo_routes.py`

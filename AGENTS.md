# Agent Notes for Local Pulse

## Repo overview

- Local Pulse is an event poster ingestion/analysis platform; core services live in `apps/ingestion`, `apps/model_service`, `apps/enrichment`, and the user-facing app in `apps/frontend`.
- Release flow (`infra/scripts/release.sh`) runs Terraform, preflight, then deploys model-service → enrichment → ingestion → frontend (admin optional) and each deploy script builds + pushes images before `gcloud run deploy`; only model-service uses buildx registry cache today.
- Cloud Run Terraform intentionally ignores runtime template/scaling drift (`infra/modules/cloud_run_service/main.tf`), so deploy scripts are the source of truth for per-service knobs (concurrency, cpu-throttling, min/max instances); any omitted deploy flag can persist as cross-env drift.
- `infra/scripts/release.sh promote` now enforces production Terraform apply (no `--skip-prod-terraform` path); it fails fast when `infra/environments/prod/terraform.tfvars` is missing.
- `infra/scripts/release.sh promote` now always suspends staging after successful prod promotion; there is no keep-staging-running path in promote.
- Promote now sanitizes ambient `PROJECT_ID/REGION/...` before staging suspension and passes staging tfvars-derived targets explicitly, preventing cross-environment suspend operations.
- `infra/scripts/release.sh staging` auto-detects changed services when `--services` is not supplied, builds through Cloud Build for changed services, writes `infra/environments/staging/service_images.auto.tfvars.json` where needed, and records a summary at `infra/generated/staging/staging-release-latest.json`.
- `infra/scripts/release.sh staging` now enforces a DNS/LB alignment guard: it aborts when `site_url` hostname A-records do not include the active staging HTTPS forwarding-rule IP (`<lb_name_prefix>-https-fr`); use `--skip-dns-check` only as explicit break-glass.
- Deploy scripts derive `APP_ENVIRONMENT` from `DEPLOY_ENVIRONMENT` (`prod/production -> production`, `staging -> staging`, local/test/dev -> `development`) in `infra/deploy/scripts/config.sh` and pass it to Cloud Run as `ENVIRONMENT`.
- `infra/scripts/staging_release.sh` auto-detects changed services; with default Cloud Build + Terraform enabled it now builds only selected services (plus `base` when needed), writes `infra/environments/staging/service_images.auto.tfvars.json`, and records a summary at `infra/generated/staging/staging-release-latest.json`.
- `infra/deploy/scripts/cleanup-artifacts.sh` now applies rollback-safer Artifact Registry retention defaults (keep most-recent 10, delete `untagged` older than one hour), and `infra/scripts/prune_artifact_registry.sh` defaults to keep-count 10 while protecting active Cloud Run tags/digests.
- `infra/scripts/release.sh suspend-staging` now removes staging LB forwarding rules by default (static IP resource kept), and the staging DNS guard in `infra/scripts/lib/staging.sh` falls back to `${lb_name_prefix}-lb-ip` when forwarding rules are suspended.
- Staging suspend now emits an explicit summary (updated/skipped/failed services and forwarding-rule outcomes); forwarding-rule delete failures are warning-level while service update failures still fail the command.
- HTTPS LB module supports `enable_http_redirect`; staging defaults it to `false` (HTTPS-only when active) to avoid paying for a staging port-80 forwarding rule while keeping the same reserved IP.
- Deploy config now derives `REGISTRY` from `AR_REPO` and ingestion/model/enrichment deploy scripts default to `--cpu-throttling`; ingestion transition updates pin `--image` during env/secret migration to avoid failures when old tags were pruned.
- Cloud Build image builds use `infra/scripts/cloudbuild_build.sh` + `infra/deploy/cloudbuild.yaml` and require explicit `_PROJECT_ID` / `_REGION` substitutions (fail-fast; no prod defaults).
- `apps/seo_site/.vinxi` and `apps/seo_site/.output` are generated SolidStart/Vinxi build artifacts and should remain ignored/non-tracked.
- Supabase remote migrations may run with a `search_path` that does not include `extensions`; when creating trigram GIN indexes, use schema-qualified operator classes like `extensions.gin_trgm_ops` (otherwise `gin_trgm_ops` may fail even after `CREATE EXTENSION pg_trgm SCHEMA extensions`).
- Model service dependencies are also declared in `apps/model_service/requirements.txt` (separate from `pyproject.toml` / `uv.lock`).
- Model service runtime imports `apps/shared` settings/fastapi_app/image_validator/database, so its dependency set spans FastAPI/Pydantic settings, dotenv + GCP Secret Manager, asyncpg/pgvector, Sentry, and Pillow/numpy/torch/torchvision.
- Sentry initialization is gated in `apps/shared/sentry_config.py` to `ENVIRONMENT=production` only; deploy scripts map `DEPLOY_ENVIRONMENT` to canonical `APP_ENVIRONMENT` and pass it to Cloud Run as `ENVIRONMENT`, and startup logs include `service`, `environment`, and `sentry_enabled`.
- README documents the pipeline flow (ingestion -> model_service -> enrichment -> frontend) and that the frontend pairs a FastAPI JSON API with a SolidJS SPA.
- SPA search endpoint is `POST /api/events/search` (`apps/frontend/api/event_routes.py`) and uses hybrid Postgres search: language-agnostic FTS on `posters.search_tsv_simple_unaccent` (config `TEXT_SEARCH_CONFIG` in `apps/frontend/constants.py`) plus `pg_trgm` trigram fallback for forgiving prefix/typo matching (SQL in `apps/frontend/repositories/event_query_repository.py`).
- Search intent extraction uses a language-agnostic `SearchPlan` derived from DB dictionaries (cities/venues/event_type/genres): see `apps/frontend/services/search_dictionary_service.py` + `apps/frontend/services/search_plan_service.py` (wired in `apps/frontend/database.py:search_events`).
- SPA search endpoint also accepts structured quick filters: `time_intent` (`today|weekend`) + `timezone` (IANA) and an optional `city` filter (wired in `apps/frontend/database.py:search_events`).
- Non-Astro SEO routes live in `apps/frontend/api/seo_routes.py`: event URLs (`/events/{city_slug}/e/{event_slug}/`, `/events/e/{event_slug}/`) now return the primary frontend shell (`dist/index.html`) with injected canonical/OG/Twitter/JSON-LD tags, while SPA routing handles the visual render; robots/sitemap/indexnow endpoints remain there. Canonical URL builders are in `apps/frontend/services/seo_url_service.py` and metadata/JSON-LD builders are in `apps/frontend/services/seo_metadata_service.py`.
- Canonical path generation from `search_blob` is centralized in `apps/frontend/services/seo_url_service.py:build_event_path_from_search_blob` and reused by both `apps/frontend/api/seo_routes.py` sitemap entries and `apps/frontend/api/edit_routes.py` IndexNow publish notifications.
- Slug-based event lookup fallback logic is centralized in `apps/frontend/services/seo_event_lookup_service.py:load_event_detail_by_slug` and reused by both `apps/frontend/api/seo_routes.py` and `apps/frontend/api/seo_data_routes.py`.
- `get_city_slug_from_event_detail` in `apps/frontend/services/seo_url_service.py` now normalizes location-derived city candidates by preferring the penultimate segment for address-like strings and stripping leading postal-code tokens (e.g. `3511 BD Utrecht` -> `utrecht`) before canonical path generation.
- Frontend event path builders in `apps/frontend/src/utils/eventSlug.ts` apply the same postal-prefix city normalization (`normalizeLocationCityCandidate`) so client-generated share URLs match backend canonical paths.
- `openEventHash` in `apps/frontend/src/utils/eventSlug.ts` must not fall back to the current page city when `event.venue_city` is missing; no-city events should open under `/events/e/{slug}/` to match canonical backend routes.
- HTTPS LB now routes `/events/*` to the primary `frontend` service; no separate SEO Cloud Run service is deployed in release scripts/Terraform.
- SolidStart SSR event runtime code lives in `apps/seo_site`; routes use `resolveCanonicalRedirectPath` in `apps/seo_site/src/lib/seoApi.ts` and throw router `redirect(..., 308)` from `apps/seo_site/src/routes/events/[citySlug]/e/[eventSlug].tsx` and `apps/seo_site/src/routes/events/e/[eventSlug].tsx` to enforce canonical event paths.
- Publish-time IndexNow notifications are triggered from `apps/frontend/api/edit_routes.py` after successful Pulse Script publish, via `apps/frontend/services/indexnow_service.py` (enabled only when `INDEXNOW_KEY` is configured).
- Terraform supports frontend optional secrets via `frontend_optional_secret_names` (`infra/stacks/local_pulse/variables.tf`, passed through env stacks); add `INDEXNOW_KEY` there to inject it into Cloud Run frontend without making it globally required.
- SEO event HTML escapes JSON-LD before embedding in `<script type="application/ld+json">` (`_escape_json_ld_for_script_tag` in `apps/frontend/api/seo_routes.py`) to prevent `</script>` breakout; preserve this when changing metadata rendering.
- `Database.get_event_by_slug` (`apps/frontend/database.py`) includes a no-city compatibility fallback for legacy `city-title--<uuid>` slugs so old share links resolve and then canonical SEO routes can redirect to modern paths.
- `useUploadModalState` (`apps/frontend/src/components/UploadModal/useUploadModalState.ts`) must not call `closeEventHash()` on initial mount when `open=false`; guard hash-closing behind an actual modal open->close transition to preserve deep-linked `/events/...` URLs.
- Upload modal deep links are routed through `apps/frontend/src/pages/landing/usePublishFlow.ts` query params (`/?upload=1&draftId=<draft_id>`), which should be used when emitting MCP `editor_url` links.
- `useEventExpansion` supports an `onPathChangeWithoutPopstate` callback for close flows where `closeEventHash()` uses `pushState` (direct-linked event pages without `lpEvent` history state), so consumers like `Landing` can resync URL-derived state (e.g., `cityContextSlug`) immediately.
- MCP onboarding/docs page route is `/mcp` in the frontend SPA (`apps/frontend/src/pages/MCPConnect.tsx`) and is the canonical user-facing setup entrypoint.
- `/mcp` visual hierarchy + typography overrides are centralized in `apps/frontend/src/styles-solidui.css`; the contents sidebar is sticky from the `md` breakpoint with active-section highlighting driven by `MCPConnect.tsx`.
- `/mcp` token management now opens through a `ModalShell` dialog in `apps/frontend/src/pages/MCPConnect.tsx` from the header/auth CTA rather than hash-jumping to a section anchor.
- `/mcp` copy notifications are rendered via SolidUI toast primitives in `apps/frontend/src/components/solidui/toast.tsx`; keep toast surfaces square (no rounded corners, no drop shadows).
- `/mcp` presentation guardrails (flat corners/shadows, section rhythm, and typography hierarchy) are centralized in `apps/frontend/src/styles-solidui.css` under the `.mcp-flat` and `.mcp-flat-page` selectors; keep MCP-specific visual overrides scoped there.
- `/mcp` uses a docs-style shell with a sticky left contents nav at `md+` and a mobile collapsible contents panel below that breakpoint; keep new sections in `NAV_ITEMS` so navigation and active-scroll tracking stay in sync.
- `/mcp` doc interactions use Solid UI primitives from `apps/frontend/src/components/solidui/*` (Kobalte-backed wrappers), so future extension should reuse those wrappers instead of bespoke accordions/tabs/popovers.
- `/mcp` flat visual mode intentionally enforces square corners and no drop shadows under `.mcp-flat-page`; strict overrides (including `!important` for radius/shadow reset) are acceptable in this page-local scope.
- `/mcp` sticky left-contents behavior depends on route-scoped overflow override (`html.mcp-flat-page, body.mcp-flat-page { overflow-x: visible; }`) because global `overflow-x: hidden` on `html/body` can break sticky anchoring.
- `/mcp` code recipe cards require explicit width guards (`.mcp-code { width: 100% }` plus `.grid > * { min-width: 0 }`) to prevent horizontal overflow in `Workflow Recipes`.
- `/mcp` endpoint docs should resolve deployment from `window.location.hostname` (`local`/`staging`/`production`/`custom`) and display the matching MCP endpoint; production is pinned to canonical `https://localpulse.nl/mcp`.
- `/mcp` token setup CTA visibility is controlled by the page-scoped `.mcp-token-cta` class in `apps/frontend/src/styles-solidui.css`; keep it explicit (fill + border + text color) rather than relying on generic utility color classes.
- `/mcp` active/selected states (sidebar current link, selected quickstart tab, expanded toggles) should reuse the same green palette tokens (`--mcp-token-cta-*`) for visual consistency.
- `/mcp` token setup modal is portal-rendered (`ModalShell`), so flat-corner overrides must target `.mcp-token-dialog` under `.mcp-flat-page` (not only `.mcp-flat` descendants).
- `/mcp` token setup dialog hierarchy/spacing is now driven by `mcp-token-dialog-*` and `mcp-token-meta-*` classes in `apps/frontend/src/styles-solidui.css`; keep token-modal visual tweaks scoped to those selectors.
- `/mcp` interactive docs controls (message-envelope toggle, quickstart tabs, copy buttons, startup toggle) must use `runWithoutScrollJump` in `apps/frontend/src/pages/MCPConnect.tsx` to prevent browser resets to `scrollY=0` during click-driven state updates.
- MCP token API stores non-recoverable hashes (`token_hash`) and metadata (`token_prefix`, expiry); plaintext secrets are only returned on create, and revocation is available via `DELETE /api/mcp/tokens/{token_id}`.
- MCP server tooling (`apps/mcp/tools/registry.py`, `apps/mcp/services/tool_handlers.py`) currently exposes draft/media CRUD and does not call agentic `prepare/apply`; end-to-end ingest currently lives in `apps/agent/api/routes.py`.
- SPA search UX lives in `apps/frontend/src/pages/Landing.tsx` + `apps/frontend/src/pages/landing/useLandingSearch.ts`; results-page search bar is `apps/frontend/src/components/SearchResultsSearchBar.tsx` and quick-filter chips are `apps/frontend/src/components/SearchIntentChips.tsx` (styles in `apps/frontend/src/styles/design-system/components/_search-intent-chips.css`). `SearchModal` is `apps/frontend/src/components/SearchModal.tsx` (styles in `apps/frontend/src/styles/design-system/components/_search-modal.css`).
- Landing source-event selection is centralized in `apps/frontend/src/pages/landing/sourceEvents.ts`; when search is active and `searchCity` is explicitly selected, city-context filtering is skipped to avoid double-filtering search results.
- Pulse Script embeds (Spotify/SoundCloud) are rendered as deferred placeholders and activated on visibility/click in `apps/frontend/src/components/PulseScriptRenderer.tsx`; Spotify auto-activation is capped to 1 iframe per renderer to avoid multiple slow third-party loads competing during expansion.
- Supabase search indexes include stored tsvectors generated from `search_blob->>'full_text'` (`posters.search_tsv` (english), `posters.search_tsv_simple` (simple), and `posters.search_tsv_simple_unaccent` (simple+unaccent)) plus GIN indexes. Typo tolerance uses `pg_trgm` trigram indexes on title/city/venue (both raw and unaccented) (`supabase/migrations/20260105143000_add_search_tsvector_and_indexes.sql`, `supabase/migrations/20260208200000_add_search_simple_and_trgm.sql`, `supabase/migrations/20260208203500_add_unaccent_search.sql`).
- Poster grid pagination is implemented in `apps/frontend/src/components/PosterGrid.tsx`: it paginates only when results would require a 4th row (rows-per-page defaults to 3, computed as `columns * rows`), with a dev-only `?debugPosterRows=<n>` override to force fewer rows for local visual QA.
- `Button` (`apps/frontend/src/components/ui/Button.tsx`) supports `size="icon-sm"` for compact square icon buttons (32px), used by pagination controls.
- All observed issues from coding agent are located at docs/observed-coding-agent-issues.md. Use that doc to avoid repeating behaviours and issues.
- Stage 0 input assembly runs through the pi-agent toolchain (runtime tools + CLI) rather than a deterministic service.
- PI runtime defaults are set in `apps/agent/settings.py` (Python) and `apps/agent/runtime/src/runner.ts` (Node); update `PI_MODEL`/`PI_THINKING_LEVEL` via env, or change these defaults and rebuild `apps/agent/runtime` (`bun run build`).
- Instagram extension metadata includes `location_name` parsed from the `/locations/` link text in `apps/agent/extension/src/content-script.ts` and is sent as part of the agentic ingest metadata payload.
- Instagram content script styles (including overlay/action button styling) live in `apps/agent/extension/overlay.css` and are loaded via `apps/agent/extension/manifest.json`.
- Current agentic ingest runs the pi-agent orchestrator for the full Prepare flow and emits a prepared bundle via `emit_prepared_bundle` (no legacy pre-input-only path).
- Draft deletion now removes linked unpublished posters (clears embeddings), and similarity/text-hash dedupe checks only consider `published = TRUE`.
- Default PI system prompt is composed from `apps/agent/prompts/system/base.txt` + `apps/agent/prompts/system/prepared_bundle_schema.txt` via `apps/agent/prompts/system/build_system_prompt`; `PI_SYSTEM_PROMPT_PATH` overrides it.
- Pi agent tool execution parses JSON from Python CLI stdout in `apps/agent/runtime/src/tools/registry.ts`, so noisy stdout can break tool calls unless JSON extraction is resilient.
- `stage_media` resolves shortened run_id prefixes when they map to a single `.agentic_runs/<run_id>` directory (see `apps/agent/pipeline/tools/staging_tools.py`).
- VERY VERY IMPORTANT: We do not want to hardcode specificity in this infra. The idea is that we are building a general-purpose infra, not specific to any language, event type, location, etc. Whatever we build must be applicable anywhere, for any type of event. Therefore, do not hardcode logic that is too specific. For anything that is just impossible to work around: LLM Agents are a perfect match. For this, look at how we've handled working around specificity in our various prompts: We choose to anonymise, sanitise our prompts and infra such that our business logic is not bound to one particular city, language, state, event type, or whatever it may be.

## Important lessons

- IMPORTANT: Always use `apply_patch` for patch-style edits; never route patch content through `exec_command` unless explicitly requested.
- IMPORTANT: When drafting tool prompts, define task context and inputs inside the prompt; don’t inject external assumptions.
- IMPORTANT: Before recommending architectural changes, review the current architecture and constraints; keep guidance aligned with the intended flow.
- IMPORTANT: Respect explicit scope/tone constraints (`spec-only`, `investigation-only`, “lighter review”); avoid implementation steps or overly strict critique when told not to.
- IMPORTANT: DO NOT RUN uv run prek run --all-files when it isn't necessary.
- IMPORTANT: Avoid `forceMount` on Kobalte `Dialog` (`ModalShell`) unless you also ensure it unmounts on close; otherwise `DismissableLayer` can leave `body { pointer-events: none }` stuck after the modal closes (bricks the page).
- IMPORTANT: On `/mcp`, click-driven state updates can trigger unexpected scroll resets to `scrollY=0`; route affected handlers through `runWithoutScrollJump` in `apps/frontend/src/pages/MCPConnect.tsx` (toggles, quickstart tab changes, copy actions).
- Frontend UI guardrails (`apps/frontend/scripts/check-ui-guardrails.ts`) block new direct `@kobalte/core/dialog` imports outside an allowlist; new dialogs should compose from existing `ModalShell`/`BaseModal` paths.

## Pipeline tooling map (static)

### Stage 1: Ingestion (Upload, Dedupe, Storage, Trigger)

Primary modules:

- `apps/ingestion/api/routes.py`: `/upload` endpoint orchestrates Stage 1.
- `apps/ingestion/core/combined_processor.py`: core orchestration.
- `apps/ingestion/core/embedding_service.py`: calls model_service `/embed`.
- `apps/ingestion/core/duplicate_checker.py`: picks best duplicate match.
- `apps/ingestion/core/storage_writer.py`: stores poster + derivatives.
- `apps/ingestion/core/storage.py`: storage backend selection (local/GCS/Supabase).
- `apps/ingestion/core/storage_utils.py`: storage key normalization/validation.
- `apps/ingestion/core/poster_repository.py`: inserts `posters` row and metadata.
- `apps/ingestion/core/poster_media_repository.py`: inserts `poster_media` rows.
- `apps/ingestion/core/video_processor.py`: transcode video + poster frame + metadata.
- `apps/shared/image_validator.py`: image validation rules.
- `apps/shared/video_validator.py`: video validation rules.
- `apps/ingestion/core/enrichment_trigger.py`: triggers Stage 2-4 (Pub/Sub or local).
- `apps/ingestion/api/auth.py`: Supabase JWT verification (`verify_upload_token`).

Key behaviors:

- Embedding + similarity search via model service to detect duplicates.
- Text hash dedupe for identical uploads.
- Validate image/video MIME types, size, and basic integrity before processing.
- For video: transcode to mp4, extract a poster frame, probe metadata, store preview + video URLs.
- Storage of primary poster + derivatives.
- Writes `posters` row (status `pending`), with metadata and embeddings.
- Optional `poster_media` inserts for multi-media uploads.
- `qr_url` is currently `None` in ingestion (no QR decode in model service).
- `published` flag is set to false for draft uploads; true for direct publish.
- Enforce max media counts (`max_poster_media_files`, `max_poster_video_files`).
- Record `uploaded_by` from Supabase JWT for quota enforcement and attribution.
- Triggers enrichment pipeline (Stage 2-4).
- Enrichment trigger uses Pub/Sub in production and synchronous runner in local mode.
- Updates `poster_drafts` when `draft_id` provided.
- Draft uploads set `poster_drafts.status=processing` before ingestion; errors set `failed`.
- Respect `primary_media_type`, `primary_sort_order`, `media_types`, and `media_order` for multi-media uploads.

### Stage 2: Pre-Enrichment (Vision + Context)

Primary modules:

- `apps/pipeline/enrichment/pre_enrichment.py`: stage 2 orchestration.
- `apps/pipeline/enrichment/services/vision_processor.py`: runs multimodal vision.
- `apps/shared/image_ingestor.py`: OpenRouter multimodal request.
- `apps/pipeline/enrichment/prompts/vision_prompt_template.py`: vision schema prompt.
- `apps/pipeline/enrichment/scrapers/website_scraper.py`: scrape + LLM synthesis.
- `apps/pipeline/enrichment/context/context_document.py`: context doc builder.
- `apps/pipeline/enrichment/services/vision_storage.py`: writes `vision_analysis`.
- `apps/pipeline/enrichment/repositories/event_repository.py`: writes `events`.
- `apps/pipeline/enrichment/services/venue_resolver.py`: venue entity storage (no external lookup by default).
- `apps/pipeline/enrichment/services/content_moderator.py`: moderation gate.

Key behaviors:

- Scrape user-provided/event URLs and synthesize a factual summary.
- Run vision analysis (poster OCR + structured JSON) with context injected.
- Entity extraction happens during vision analysis; Stage 3 only enriches the extracted entities (no new entity discovery).
- Fetch existing event types and inject them into the vision prompt for taxonomy consistency.
- Validate moderation flag; reject if unsafe.
- Build a context document from poster + scrape + metadata.
- Insert `events` rows with normalized datetime + pricing parsing, then `vision_analysis` row.
- Store venue entity (as an entity record) using venue resolver even when external lookup is disabled.
- Register any new `event_type` extracted from vision results.
- Update poster status to `pending_enrichment`.
- Context document entity lines only include `Spotify:` URLs (no match confidence) via `format_spotify_data`, and enrichment appenders insert `(no top tracks available)` when tracks are missing (`apps/pipeline/enrichment/context/formatters.py`, `apps/pipeline/enrichment/context/appenders.py`).

### Stage 3: Deep Enrichment (Entities)

Primary modules:

- `apps/pipeline/enrichment/deep_enrichment.py`: stage 3 orchestration.
- `apps/pipeline/enrichment/services/entity_enrichment_runner.py`: enrichment runner.
- `apps/pipeline/enrichment/services/entity_ranker.py`: top entity selection.
- `apps/pipeline/enrichment/services/entity_cache.py`: cache hits/misses.
- `apps/pipeline/enrichment/services/non_music_providers.py`: Instagram/Website/etc.
- `apps/pipeline/enrichment/extractors/spotify_extractor.py`: Spotify API.
- `apps/pipeline/enrichment/extractors/soundcloud_extractor.py`: SoundCloud API.
- `apps/pipeline/enrichment/services/context_document_updater.py`: append enrichment.
- `apps/pipeline/enrichment/services/enriched_entity_store.py`: writes `entities`.
- `apps/pipeline/enrichment/services/context_matcher_gate.py`: optional LLM gate.

Key behaviors:

- Rank entities by importance (vision). Take top 5 (non-venue).
- Enrich via provider registry (Spotify, SoundCloud, Instagram, etc.).
- Entity enrichment runs entities sequentially; Spotify candidate detail fetches are also sequential per entity.
- Entity enrichment actually runs concurrently with `ENTITY_ENRICHMENT_CONCURRENCY_LIMIT`, and Spotify candidate detail fetches run in parallel with a semaphore (blocking spotipy calls are wrapped in `asyncio.to_thread`).
- Providers within a single entity are invoked via `asyncio.gather`, but Spotify uses blocking spotipy calls (sync) in its provider/extractor.
- Cache entities by region and type to avoid repeated enrichment.
- Append enrichment sections to context doc (Spotify/SoundCloud sections).
- Write enriched entities to `entities` table.
- Update poster status to `enriched`.

### Stage 4: Compiler (Pulse Script)

Primary modules:

- `apps/pipeline/enrichment/compiler/pulse_compiler.py`: compiler logic.
- `apps/pipeline/enrichment/compiler/prompts/compiler_agent_prompt.md`: prompt.
- `apps/pipeline/compiler/search_blob_extractor.py`: extract search_blob.
- `apps/pipeline/enrichment/repositories/compiler_repository.py`: DB writes.
- `apps/shared/html_sanitizer.py`: sanitation for pulse script.

Key behaviors:

- Load `context_document` from `vision_analysis`.
- Call text LLM with compiler prompt to produce Pulse Script.
- Clean output + dedupe headliner Spotify embed.
- Extract search_blob and store it alongside compiled script.
- Merge venue data into search_blob and ensure a maps URL fallback if missing.
- Update poster status to `compiled` and set `compiled_at`.

### Orchestration

- `apps/pipeline/enrichment/services/enrichment_service.py` (stage ordering + compile cost flush).
- `apps/pipeline/enrichment/local_runner.py` (local sync run).

# Changes outside current work/task

- If you notice changes outside your current work: ignore them. That's an adjacent agent or the user/dev working on changes.

## Devcontainer networking

- Inside the devcontainer, `localhost` refers to the container, not the host machine.
- To access host services (e.g., dev servers running on the host), use `host.docker.internal` instead of `localhost`.
- Example: `http://host.docker.internal:3100` for the admin frontend, `http://host.docker.internal:8002` for the admin API.
- Vite configs have `allowedHosts: ['host.docker.internal']` to permit browser access from within the container.
- `.devcontainer/post_install.py` rewrites Codex MCP `url = "http://localhost:..."` style entries to `host.docker.internal`, enforces `startup_timeout_sec = 60` for `mcp_servers.linear`/`mcp_servers.sentry`, and can disable specific MCP sections via `DEVC_DISABLE_MCP_SERVERS` (comma/space/semicolon-separated names).

## Git hooks

- pre-commit is no longer used in this repo. Use `prek` with the existing `.pre-commit-config.yaml`.
- Install hooks with `uv run prek install -f` (especially if pre-commit hooks were installed previously).
- Run hooks with `uv run prek run --all-files` or `uv run prek run --files <paths>`.
- `.pre-commit-config.yaml` pre-commit stage currently runs `ruff`/`ruff-format`, `vulture` (full `apps/` scan), frontend `tsc` (full `apps/frontend` typecheck), `eslint`, `prettier`, `stylelint`, `lint:tokens`, `lint:ui`, `bandit`, `zizmor`, and standard `pre-commit-hooks`; dependency audits (`pip-audit`, `bun audit`) run only on `pre-push`.
- If `uv run` cannot write `.venv-container` due to permissions, set `UV_PROJECT_ENVIRONMENT=.venv`.

## Python tooling

- The repo pins Python 3.14 via `.python-version` so `uv run` defaults to 3.14.
- Deploy Dockerfiles and deploy scripts currently target Python 3.11 base images (including `base:python-3.11` and model_service), and `scripts/local/start.sh` probes python3.14/3.12/3.11/3.10.
- GitHub Actions CI runs Python 3.11 for `lint-python`/`test-python` (see `.github/workflows/test.yml`); avoid relying on 3.14-only behavior.
- Local model service default is `http://localhost:8082` (`scripts/local/start.sh` exports `MODEL_SERVICE_URL`; embedding service logs when missing).
- `scripts/local/start.sh` now starts the MCP service on `http://localhost:8004` (transport endpoint `http://localhost:8004/mcp`) and exports `MCP_API_URL`.
- `scripts/local/start.sh` prefers the `.python-version` value when present; otherwise it selects the first available Python in its probe list (python3.14, then 3.12/3.11/3.10) and sets `UV_PYTHON`.

## Frontend tests

- Frontend app lives in `apps/frontend`; run Vitest via `cd apps/frontend && bun run test:coverage`.
- If the SPA seems “stuck” on old code during local dev, check for a stale service worker/cache; dev bootstrap best-effort unregisters SW + clears Cache Storage in `apps/frontend/src/index.tsx`.
- Playwright visual regression specs live in `tests/visual/` (config: `playwright.config.ts`); run targeted checks like `bunx playwright test tests/visual/mobile-carousel.spec.ts`.

## Repo-wide tests

- Full suite: `UV_PROJECT_ENVIRONMENT=.venv bun run tests` (runs `uv run pytest` then `cd apps/frontend && bun run test:coverage`).
- GitHub Actions CI runs via `.github/workflows/test.yml` (“Code Quality & Tests”) and should execute for all PRs to keep lint/tests consistent across feature branches.
- CI `test-python` does not build the extension bundle; tests should read `apps/agent/extension/src` when `dist/` is absent.
- MCP test suites should live under top-level `tests/mcp/` (not `apps/mcp/tests/`) to match repository test organization.

## Admin analytics deploy

- Admin analytics is intentionally disabled in default staging (`enable_admin_analytics=false`) and should not be deployed unless explicitly requested.
  - Script (if needed): `infra/deploy/scripts/admin_analytics.sh`.

## Deploy layout

- Deploy docs: `infra/README.md` and `infra/docs/`.
- Terraform: `./infra/scripts/tf.sh <prod|staging> init|plan|apply`.
- Terraform imports: `./infra/scripts/tf.sh <prod|staging> import <resource-address> <id>`.
- `infra/scripts/tf.sh` prefers OpenTofu (`tofu`) when available; otherwise uses `terraform` (or Dockerized Terraform if neither is installed).
- Release (canonical): `./infra/scripts/release.sh staging`, `./infra/scripts/release.sh promote`, `./infra/scripts/release.sh suspend-staging`.
- Staging DNS is currently external (Porkbun NS); `staging.localpulse.nl` A-record must match the active staging HTTPS forwarding-rule IP (`lp-staging-https-fr`) or managed cert provisioning will fail.
- Staging release flow: `./infra/scripts/release.sh staging --image-tag "$(git rev-parse --short HEAD)"`.
- If an LB backend service is being removed from `google_compute_url_map` path rules (for example Astro teardown), do a one-time targeted apply for the URL map first, then run a full apply; this avoids GCP `resourceInUseByAnotherResource` errors while the backend is still referenced.
- Promote flow: `./infra/scripts/release.sh promote`.
- Staging suspension: `./infra/scripts/release.sh suspend-staging`.
- Runtime config discovery (bootstrap tfvars): `./infra/scripts/export_runtime_config.sh --environment <env>`.
- Per-service deploy scripts: `infra/deploy/scripts/*.sh` (targeted deploys/hotfixes).

## Docs

- `docs/` is gitignored; new files under `docs/specs/` won't appear in git status unless unignored.

## Frontend analytics + CSP

- Frontend CSP is set in `apps/frontend/main.py`; allowlisting new external scripts (e.g., GA4 `googletagmanager.com`) or beacons (e.g., `google-analytics.com`) must be added to `script-src`/`connect-src`.
- GA4 measurement ID is hardcoded in `apps/frontend/src/lib/ga4.ts` (`GA_TAG_ID`), not env-configurable.

## URL validation (SSRF safety)

- `apps/shared/url_validator.py` blocks private IPs/metadata hosts; `ALLOW_LOCAL_URLS` is honored only in non-Cloud Run environments (ignored in Cloud Run).

## Agent service

- `apps/agent/` contains a self-contained agentic ingestion path; entrypoint is the FastAPI service at `apps/agent/main.py` (`/api/agentic/ingest`).
- Agentic prepare/apply endpoints live in `apps/agent/api/routes.py`: `/api/agentic/prepare` (compute-only bundle) and `/api/agentic/apply` (deterministic writes).
- Agentic pipeline follows Prepare→Review→Apply: Prepare avoids canonical DB writes and Apply is deterministic; static pipeline remains for parity until agentic quality wins.
- Pre-input chain (search→rank→scrape→build_inputs/build_context) should remain unchanged unless fixing a concrete bug; optimize via parallelized search/scrape.
- Agent code is organized as `pipeline/` (ops + helpers), `storage/` (DB pools/stores), `models/` (schemas), `util/` (shared helpers), `runtime/` (pi-agent), and `extension/` (browser extension).
- Schema changes in core ingestion/enrichment DB tables must be reflected in `apps/agent/models/schemas.py` to keep agentic apply/create payloads aligned.
- Agentic prepare can call `python -m apps.agent.cli enrich-entities` to add Spotify/SoundCloud data without DB writes.
- `python -m apps.agent.cli enrich-entities` supports `--use-db-cache` to opt into DB-backed entity_cache when a database URL is available.
- Context docs can be built from `apps/pipeline/enrichment/context/context_document.py` using poster_text, vision_context, events, entities, and optional website/ticketing/event_page content inputs.
- Static model-service only exposes `/embed` (no QR decode); ingestion pipeline sets `qr_url=None` in `apps/ingestion/core/combined_processor.py`.
- Static pre-enrichment builds `context_document` via `scrape_and_synthesize_websites` (summary + structured_content) before vision analysis in `apps/pipeline/enrichment/pre_enrichment.py`.
- Deep enrichment registers non-music providers by default (Instagram, EventPlatform, WebsiteMetadata, Wikipedia) plus Spotify/SoundCloud if credentials are set (`apps/pipeline/enrichment/deep_enrichment.py`).
- Agent scraping is batch-only via `scrape-websites` to mirror static pre-enrichment behavior.
- Agent README is now extension-first; legacy CLI is marked deprecated in favor of `/api/agentic/ingest`.
- Ingestion service `/upload` accepts user input fields (`user_provided_urls`, `ticketing_url`, `location_hint`, `venue_place_id`, `extra_context`) via multipart form and applies per-user upload quotas for all users.
- Ingestion `/upload` accepts `draft_id` to update `poster_drafts.status` (`processing` → `ready`/`failed`), and drafts become ready when poster status is `compiled` or `enriched` (`DRAFT_READY_POSTER_STATUSES`); upload quotas apply to all users (no allowlist bypass).
- Ingestion `/upload` supports optional `primary_media_type`, `media_files`, `media_types`, and `media_order` for multi-media uploads; agentic ingest currently sends only a single media file (image or video).
- Legacy agent CLI only provides helper utilities (scrape/context/validate/enrich/metrics); direct DB create/apply flows are removed in favor of `/api/agentic/ingest`.
- Agentic search utilities live in `apps/agent/search` (Exa client, query builders, ranking/evidence), and `/upload` payload synthesis is in `apps/agent/pipeline/input_mapping.py`.
- `apps/agent/pipeline/scrape_websites.py` falls back to Exa Contents when OpenRouter credentials are missing or a batch scrape fails.
- Exa search metrics events (units + estimated cost) are appended to `.agentic_runs/<run_id>/events.jsonl` via `apps/agent/search/metrics.py`.
- Run completion appends a `run_completed` event with duration and aggregated search metrics in `apps/agent/api/run_registry.py`.
- Run-level metrics summary is stored in `.agentic_runs/<run_id>/run_metrics.json`.
- Agentic ingest accepts `search_overrides` JSON (optional) to tune Exa search/contents per run.
- Agentic input artifacts (`search_candidates.json`, `agentic_trace.json`, `inputs.json`) are produced by the pi-agent toolchain and written under `.agentic_runs/<run_id>/`.
- Agentic scraping uses Exa contents when available and a structured fallback with a local semaphore of 5 (`apps/agent/pipeline/scrape_websites.py`).
- Agentic prepare (`apps/agent/pipeline/prepared_bundle.py`) now overlaps user-URL scraping with vision using a short timeout, then uses a context hint when scrape is slow.
- Agentic Apply/Ingest enforces the same per-user poster upload quota as ingestion (`MAX_POSTERS_PER_USER`) for non-admin users (see `apps/agent/api/routes.py:_enforce_agentic_upload_quota`).
- `apps/agent/pipeline/context_builder.py` maps extension metadata into SearchContext for agentic runs.
- `python -m apps.agent.cli aggregate-run-metrics --date YYYY-MM-DD` writes daily run metrics summaries to `docs/agent_metrics/`.
- Agentic run artifacts may include `invalid_urls.json` and `input_url_validation_failed` events when input URL validation drops unsafe URLs.
- Run artifacts store **redacted** Instagram metadata (URLs + counts) rather than raw captions/mentions.
- Agent `/api/agentic/ingest` now runs the agentic prepare/apply pipeline directly (no static ingestion/enrichment), auto-creates drafts via the frontend `/api/drafts` API when `draft_id` is missing, and updates draft status/metadata after apply.
- `/api/agentic/ingest` (apps/agent/api/routes.py) now runs the orchestrator prompt to produce a prepared bundle, then applies it; `/api/agentic/prepare` + `/api/agentic/apply` expose the split flow, and the extension background posts to `/api/agentic/ingest` when ingestMode=agentic (default/enforced in sidepanel), so there is no UI toggle for manual apply yet.
- `/api/agentic/ingest` currently calls `prepare_bundle(..., scraper_mode="exa", ...)` (hardcoded), while `/api/agentic/prepare` accepts `scraper_mode` (`exa|llm|hybrid`); this means ingest-path runs can still incur Exa usage unless the flow is changed.
- Agent rate limits are enforced in-memory per user (`ingest_rate_limit_per_minute`, `status_rate_limit_per_minute`) via `apps/agent/api/rate_limiter.py`.
- Agent service enables CORS via `create_app(..., enable_cors=True)` and currently inherits shared defaults `allow_origins=["*"]` + `allow_credentials=True` from `apps/shared/fastapi_app.py`; tighten origins explicitly for production.
- Chrome extension MVP lives in `apps/agent/extension/` (manifest + background/content/popup/options) and uses `/?upload=1&draftId=` deep-links to open the upload modal for review.
- Extension popup/options UI is now SolidJS + Vite; build output lives in `apps/agent/extension/dist` and the manifest points there (`apps/agent/extension/vite.config.ts`).
- Extension options include a dev-only DOM snapshot logging toggle; content script stores redacted HTML snapshots in `chrome.storage.local` for selector debugging.
- Extension media fetch diagnostics are toggled via `debugMediaFetch` (stored in `chrome.storage.sync`) and written to `lpMediaDiagnostics` in `chrome.storage.local`.
- Instagram extension fallback can use the Info API (`https://i.instagram.com/api/v1/media/<id>/info/`) with `X-IG-App-ID` and browser cookies (`credentials: include`) to resolve video URLs.
- Agent emits `artifact_written` events in `.agentic_runs/<run_id>/events.jsonl` whenever run artifacts are saved (ingest_request, search_candidates, inputs, etc.).
- Agent scraping now prefers Exa contents only; OpenRouter-based scraping is disabled, and Spotify/SoundCloud enrichment is opt-in via explicit provider lists.
- Agent run events stream via SSE at `/api/agentic/runs/{run_id}/events`, and the extension popup uses a fetch-based SSE client with auth headers to update progress.
- Extension manual mode now creates a draft and uploads media via the frontend draft APIs before opening the upload modal (`/?upload=1&draftId=`).
- Agentic ingest responses include `idempotency_hit` to allow extension UI to show “already ingested” status.
- Agentic ingest rate limiting uses an in-memory `RateLimiter` keyed by user email (`ingest_rate_limit_per_minute` default 12/min), and `/api/agentic/ingest` reads uploads into memory before spawning `_run_ingest` via `asyncio.create_task` (parallel runs share the same process).
- Agentic ingest infers `media_type` from upload filename/content-type in `apps/agent/api/routes.py` (`_infer_media_type`).
- Agentic ingest/prepare now use agentic inputs (`assemble_ingestion_metadata`) and then call deterministic `prepare_prepared_bundle` before Apply; the full orchestrator bundle emit is no longer used.
- Agentic inputs persist the latest `vision_analyze` tool output (if present) into `pre_input_outputs["vision_result"]`, and deterministic prepare reuses it to skip a second vision call.
- Agentic `scrape_websites` skips social media domains (Instagram, Facebook, TikTok, X/Twitter, Threads, etc.) to avoid blocked scraping.
- `scripts/local/stream_pi_logs.py` now surfaces `token_usage` events and uses prompt tokens for ctx display when available.
- Debug bundles for run artifacts are available locally at `/api/agentic/runs/{run_id}/debug-bundle` (disabled in production).
- Agent run status is tracked in-memory via `apps/agent/api/run_registry.py` and persisted for debugging in `.agentic_runs/<run_id>/`.
- Agent run registry now purges terminal runs from memory after `RUN_REGISTRY_RETENTION_SECONDS` (default 24h) to avoid unbounded growth.
- Agentic run triage: get `run_id` from `/api/agentic/ingest` response or extension; inspect `.agentic_runs/<run_id>/` (`events.jsonl`, `pi_events.jsonl`, `pi_log.jsonl`, `ingest_request.json`, `inputs.json`, `search_candidates.json`, `agentic_trace.json`, `prepared_bundle*.json`, `apply_result.json`, `run_metrics.json`, `invalid_urls.json`), and stream live events via `/api/agentic/runs/{run_id}/events` (SSE) or `/api/agentic/runs/{run_id}/events/ws` (Authorization header required).
- Embedding vectors from `embed_media` are persisted to `.agentic_runs/<run_id>/embedding_payload.json` and injected during Apply if the prepared bundle omits `embedding_vector`.
- `scripts/local/stream_pi_logs.py` now shows approximate context size in tokens (`ctx=...t`) and can show percent of a window if `PI_CONTEXT_WINDOW_TOKENS` (or `LP_CONTEXT_WINDOW_TOKENS`) is set.
- Local-only cleanup (dedupe reset): use `psql "$SUPABASE_DATABASE_URL"` (localhost) to find the latest poster with embeddings (`SELECT poster_id, status, created_at FROM posters WHERE embedding_mobilenet IS NOT NULL AND status NOT IN ('failed','rejected') ORDER BY created_at DESC LIMIT 1;`) and delete it if needed (`DELETE FROM posters WHERE poster_id = '<id>';` cascades to `poster_media`, `events`, `entities`, `vision_analysis`, etc.).
- Agentic prepare stages media in storage (SupabaseStorageBackend) and now stores Supabase staging paths as `supabase://<bucket>/<object_key>` so apply downloads via the service role key without relying on public URLs; vision uses local temp files.
- Agent runtime scaffold lives in `apps/agent/runtime` with a pi-agent-core tool registry that shells out to new CLI helpers (`search-exa`, `rank-candidates`, `rank-candidates-batch`, `assemble-ingestion-metadata`, `validate-inputs`).
- `PI_SYSTEM_PROMPT_PATH` can override the system prompt file; when unset, the runner composes from `apps/agent/prompts/system/base.txt` + `apps/agent/prompts/system/prepared_bundle_schema.txt`.
- Agentic ingest/prepare now always routes through the composed system prompt and expects `emit_prepared_bundle` output.
- `PI_OUTPUT_TOOL`/`PI_OUTPUT_FILE` allow the pi runner to persist a non-`assemble_ingestion_metadata` tool result (default `inputs.json`) for orchestrated outputs.
- Orchestrated runs now write per-tool output logs to `.agentic_runs/<run_id>/tool_outputs/<tool>.jsonl` and store the latest output tool payload in `.agentic_runs/<run_id>/orchestrator_state.json`.
- Node-based agent runtime tests expect `apps/agent/runtime` dependencies installed via `bun install --frozen-lockfile` (bun.lock lives in that directory).
- Pi agent defaults to Codex (`PI_PROVIDER=openai-codex`, model `gpt-5.2`, thinking `low`) using `~/.codex/auth.json` (`CODEX_AUTH_PATH` override) and `tokens.access_token`. `PI_PROVIDER=openai` requires `OPENAI_API_KEY`; `PI_PROVIDER=openrouter` uses `OPENROUTER_LOCAL_AGENT_KEY`/`OPENROUTER_API_KEY`. The local pi-ai patch (`apps/agent/runtime/scripts/patch-pi-ai.js` via postinstall) is still required for tool-call reasoning content.
- `/api/agentic/ingest` now invokes the pi agent runner via `apps/agent/pipeline/pi_orchestrator.py`, which writes `pi_events.jsonl` and `inputs.json` artifacts and streams pi events alongside run events.
- Pi agent runtime (`apps/agent/runtime/src/runner.ts`) does not set a `sessionId` on the pi-agent-core `Agent`; session IDs are only captured from pi events into `.agentic_runs/<run_id>/session.json` and stored on the run registry.
- Pi agent STATUS log lines are written to `.agentic_runs/<run_id>/pi_log.jsonl` and also appended as `agent_log_line` entries in `pi_events.jsonl`.
- Agent runtime caches the most recent `build_search_plan` context and falls back to it for `rank_candidates_batch` when the tool call omits `context`.
- `scripts/local/start_extension.sh` no longer exists; local extension development is integrated into `scripts/local/start.sh` (includes extension build/watch + starts the agent API).
- `scripts/local/extension_prod.sh` is the prod-bridge script: it sources root `.env`, maps `SUPABASE_*_PROD` values onto canonical `SUPABASE_*` env vars (plus `DATABASE_URL` alias), and defaults `AUTH_BYPASS=false`, `LOCAL_MODE=false`, and `ALLOW_LOCAL_URLS=false`.
- `scripts/local/extension_prod.sh` is the local-only extension bridge for prod data: it maps `*_PROD` Supabase/SITE_URL vars, forces non-bypass auth flags, starts a local model service (`127.0.0.1:8082` by default), then starts the local agent API (`127.0.0.1:8003` by default).
- Agentic vision tool lives in `apps/agent/pipeline/vision_tool.py` and calls OpenRouter or OpenAI depending on `PI_PROVIDER`, using the same `pi_model` and shared prompt template copied into `apps/agent/prompts/vision_prompt*.py`.
- Agentic prepare pipeline (`apps/agent/pipeline/prepared_bundle.py`) uses `PiTextClient` + `run_vision_analysis` (PI_PROVIDER/PI_MODEL) for vision, compiler/verifier prompts, and LLM scrape synthesis (OpenRouter only if PI_PROVIDER=openrouter).
- Agentic vision integration test (`tests/agent/test_vision_tool_integration.py`) is gated by `RUN_AGENTIC_VISION_INTEGRATION=1` and `OPENROUTER_LOCAL_AGENT_KEY` (skips otherwise).
- Agentic run events can also be streamed over websocket at `/api/agentic/runs/{run_id}/events/ws` (Authorization header required; query params are not supported).
- Agent vision prompt/template helpers now re-export the static pipeline prompt builders (`apps/pipeline/enrichment/prompts`) to prevent drift.
- Agent enrichment defaults include Spotify/SoundCloud when credentials exist; pass an allowlist to restrict providers.
- Extension scripts now live in `apps/agent/extension/src` (TypeScript) and are built to `apps/agent/extension/dist`; the default popup UI is `dist/ui/options.html` (also used for the options page).
- Production deploy tooling does not yet include an agent service target (`infra/deploy/scripts/gcp.sh` and `infra/deploy/scripts/preflight.sh` only cover frontend/ingestion/enrichment/model/admin), and extension defaults still point to local URLs (`http://localhost:8003`, `http://localhost:3000`) in `apps/agent/extension/src/shared.ts` and `apps/agent/extension/ui/lib/settings.ts`.
- Ingestion API registers both `/api/v1/*` and `/ingestion/api/v1/*` when `INGESTION_PATH_PREFIX` is set (default `/ingestion` in shared settings), so the LB `/ingestion/*` route does not require path rewrite for current builds.
- Deploy scripts push `:latest` images and reference secret version `latest`, while Cloud Run revisions resolve immutable image digests (`gcloud run revisions list`); use revision-level rollback/pinning for safe recoveries.
- Deploy/release scripts support service-scoped releases via `--services`, Cloud Build parallel image builds via `--build-cloudbuild`, and no-rebuild promotion via `--skip-build` (promote reuses the same image tag).
- Infra operator docs live under `infra/docs/` (tracked even though root `docs/` is gitignored); runbooks/checklists are under `infra/docs/guides/` and historical notes under `infra/docs/archive/`.
- Cloud Build submit uses a custom service account; `gcloud builds submit --service-account` expects a fully-qualified SA resource name (`projects/<id>/serviceAccounts/<email>`) and Cloud Build YAML must specify `options.logging: CLOUD_LOGGING_ONLY` (or equivalent) when using a custom SA.
- For fresh/replace-heavy staging Terraform applies, release pins Cloud Run images via `infra/environments/staging/service_images.auto.tfvars.json` to avoid relying on `:latest` (and staging sets `enable_artifact_registry=false` to avoid fighting over a shared Artifact Registry repo).
- Cloud Run prod/staging services are currently in `europe-west1`; inspect secret env refs with `gcloud run services describe <service> --region=europe-west1 --format=json | jq` (staging uses pinned secret versions for some `SUPABASE_*` and `MODEL_SERVICE_URL`).
- Instagram-specific extension logic now lives under `apps/agent/extension/src/sites/instagram` (metadata extraction + media helpers).
- Extension UI primitives (Button/IconButton + Heroicons) live in `apps/agent/extension/ui/components`, with panel styling in `apps/agent/extension/ui/styles.css`.
- Agent runtime TypeScript is bundled via `bun run build` to `apps/agent/runtime/dist/runner.js` (default `PI_AGENT_SCRIPT`).
- `scripts/local/start.sh` now auto-builds the agent runtime and starts watch builds for the extension (disable with `LP_AGENT_RUNTIME_BUILD=0` or `LP_EXTENSION_WATCH=0`).
- Pulse Script verifier prompt guidance lives in `apps/agent/prompts/pulse_script_verifier_instructions.txt`.
- Agentic extra*context formatting lives in `apps/agent/pipeline/input_mapping.py`; Stage 0 caps are enforced by the pi-agent toolchain and its usage patterns.
- Pi runtime now caches Inputs JSON metadata for build_search_plan/vision defaults and can pass ranked candidate URLs into assemble-ingestion-metadata via `apps/agent/runtime/src/tools/registry.ts` + `apps/agent/cli.py`.
- Agentic `prepare_bundle` (`apps/agent/pipeline/prepared_bundle.py`) overlaps scrape + vision, runs moderation, uses `InMemoryEntityCache`, and runs a compile+verifier loop (`MAX_VERIFIER_ATTEMPTS=2`) with concurrent `validate_pulse_script` and `verify_pulse_script`.
- Deterministic `apply_prepared_bundle` revalidates `search_blob`, runs duplicate checks only when `publish=True`, writes posters/events/vision/entities/compilation in one transaction, and registers event types after commit (`apps/agent/pipeline/prepared_bundle.py`).
- Entity enrichment runs concurrently across entities using `ENTITY_ENRICHMENT_CONCURRENCY_LIMIT` (`apps/pipeline/enrichment/services/entity_enrichment_runner.py`); provider calls are still bounded by per-provider semaphores.
- Deterministic Stage 0 orchestration has been removed; `/api/agentic/prepare` and `/api/agentic/ingest` use `run_pi_agent()` for inputs.
- `scripts/local/start.sh` serves SPA dev at `http://localhost:3000` and frontend API/SEO SSR at `http://localhost:8000`; local SEO migration checks should validate both surfaces.
- Astro migration execution is now tracked as a single staging-first task in Linear (`MAK-179`), with full staging implementation + validation before production promote (no phased production canary split).

## Admin analytics auth

- Admin analytics frontend auth state is managed in `apps/admin_platform/src/stores/adminAuth.ts` and pulls config from `/api/auth/config`.

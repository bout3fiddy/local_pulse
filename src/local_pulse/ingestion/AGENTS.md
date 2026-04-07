# Ingestion Agent Guide

## Scope

- Applies to `src/local_pulse/ingestion/**`.
- Covers ingestion API routes, upload orchestration, ingestion core services, and the synchronous `PublishService`.

## Guardrails

- `PublishService` (`core/publish_service.py`) is the only writer for new events. It runs synchronously inside `POST /api/drafts/{id}/publish` (gated by `settings.publish_v2_enabled`, on by default in Phase 4+). Pipeline: validate `EventDraftData` → normalize tags → run safety (text + NSFW image) in parallel → `StructuredDedupeService` → upsert posters/events/poster_media → build search_blob → return canonical event URL.
- Safety is two narrow LLM calls (`safety_moderator.py` for text, `nsfw_image_checker.py` for the primary poster image). Both use `OpenRouterClient` against the configured `text_model`/`multimodal_model` (Gemini Flash Lite). Both fail closed on timeout or transport error.
- Tags are free entry. `shared/tag_normalizer.py` lowercases, slugifies, and dedupes them; the result lands in `events.tags TEXT[]`. Do not reintroduce `genre_tags`/`vibe_tags`/`type_tags` columns.
- The legacy `POST /api/v1/upload` multipart route returns 410 Gone when `publish_v2_enabled` is on. The route is preserved only for the test mode where the flag is off; do not add new functionality to it.
- Draft state machine is `uploading → ready | failed`. There is no `processing` state in new code; legacy rows were swept by Migration 3.
- Reuse shared validators (`validate_image_upload`, `validate_video_upload`) and storage key validation (`validate_destination_key`) instead of duplicating boundary logic.
- Keep dedupe metadata-first and do not introduce embedding-runtime or model-service dependencies back into ingestion paths.
- Do not reintroduce vision/copywriter/scrapers/ABSURD/entity-enrichment code. Those subsystems were deleted in Phase 5 of the "remove enrichment pipeline" refactor.
- Use hard cutovers for refactors; avoid fallback branches unless explicitly approved with owner/removal tracking.
- In Python ingestion modules, only keep `from __future__ import annotations` when runtime-safe typing depends on postponed evaluation (for example unquoted forward references or `TYPE_CHECKING`-only type imports).

## Validation

- PublishService unit tests: `uv run pytest tests/ingestion/test_publish_service.py`
- Safety modules: `uv run pytest tests/ingestion/test_safety_moderator.py tests/ingestion/test_nsfw_image_checker.py`
- Tag normalizer: `uv run pytest tests/shared/test_tag_normalizer.py`
- Route/unit coverage: `uv run pytest tests/ingestion/test_ingestion_routes.py`
- Draft publish v2 branch: `uv run pytest tests/frontend/test_publish_v2_branch.py`
- Optional broader ingestion suite: `uv run pytest tests/ingestion`

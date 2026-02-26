# Ingestion Agent Guide

## Scope

- Applies to `src/local_pulse/ingestion/**`.
- Covers ingestion API routes, upload orchestration, and ingestion core services.

## Guardrails

- Keep `upload_poster` in `src/local_pulse/ingestion/api/routes.py` orchestration-focused; phase-specific logic belongs in dedicated helpers.
- Preserve draft upload semantics: draft uploads remain unpublished until explicit publish and draft status transitions stay explicit (`processing` -> `ready`/`failed`).
- Reuse shared validators (`validate_image_upload`, `validate_video_upload`) and storage key validation (`validate_destination_key`) instead of duplicating boundary logic.
- Keep dedupe metadata-first and do not introduce embedding-runtime or model-service dependencies back into ingestion paths.
- Use hard cutovers for refactors; avoid fallback branches unless explicitly approved with owner/removal tracking.
- In Python ingestion modules, only keep `from __future__ import annotations` when runtime-safe typing depends on postponed evaluation (for example unquoted forward references or `TYPE_CHECKING`-only type imports).

## Validation

- Route/unit coverage: `uv run pytest tests/ingestion/test_ingestion_routes.py`
- Draft publish gating coverage: `uv run pytest tests/ingestion/test_publish_gating_backend.py`
- Optional broader ingestion suite: `uv run pytest tests/ingestion`

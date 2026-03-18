---
owner: backend
last_verified: 2026-02-19
---

# Backend Pipeline Context

## Core services

- `src/local_pulse/ingestion`: upload, validation, dedupe, storage, and enrichment trigger.
- `src/local_pulse/pipeline`: pre-enrichment, deep enrichment, copywriter, orchestration.
- `apps/model_service`: embeddings/model endpoints used by ingestion.
- `src/local_pulse/shared`: cross-service settings, validators, and shared utilities.

## Static pipeline stages

- Stage 1 (ingestion): ingest media, dedupe, persist poster/media, trigger enrichment.
- Stage 2 (pre-enrichment): scrape/summarize context, run vision analysis, write events + vision artifacts.
- Stage 3 (deep enrichment): enrich extracted entities via providers/caches and append context.
- Stage 4 (copywriter): write event copy, persist structured output and `search_blob`, mark compiled.

## Safety and consistency notes

- Keep schema changes synchronized across services that share ingestion/enrichment payloads.
- Preserve async I/O and bounded-query patterns in pipeline services.
- Avoid introducing provider-specific hardcoded assumptions; keep extraction/enrichment generalizable.

-- Phase 6 of "Remove enrichment pipeline":
-- Hard-drop the schema artifacts that powered the legacy vision/copywriter
-- /scrapers/ABSURD pipeline. By the time this migration runs, the
-- application code that referenced any of these tables/columns has been
-- deleted in Phase 5 and the new ``PublishService`` has been the only
-- writer for at least one release.
--
-- Decision per user (2026-04-08): hard-delete vision_analysis with no
-- archive. The contents are no longer useful for any reader.

-- Drop the AI vision analysis table.
DROP TABLE IF EXISTS public.vision_analysis CASCADE;

-- Drop the entity-enrichment side tables (artists/venues/promoters
-- enriched via Spotify, Google Places, etc.). They were already
-- decoupled by an earlier refactor; this is the final cleanup.
DROP TABLE IF EXISTS public.entities CASCADE;

-- Drop the ABSURD workflow runtime tables and schema.
DROP TABLE IF EXISTS public.enrichment_publications CASCADE;
DROP TABLE IF EXISTS public.enrichment_selections CASCADE;
DROP TABLE IF EXISTS public.enrichment_artifact_edges CASCADE;
DROP TABLE IF EXISTS public.enrichment_step_attempts CASCADE;
DROP TABLE IF EXISTS public.enrichment_artifacts CASCADE;
DROP TABLE IF EXISTS public.enrichment_lineages CASCADE;
DROP SCHEMA IF EXISTS absurd CASCADE;

-- Drop the obsolete enrichment_jobs queue table (used by the deleted
-- enrichment_worker queue consumer).
DROP TABLE IF EXISTS public.enrichment_jobs CASCADE;

-- Drop the legacy structured tag arrays from `events`. The new flow uses
-- a single ``events.tags`` column written by ``PublishService``.
ALTER TABLE events
    DROP COLUMN IF EXISTS genre_tags,
    DROP COLUMN IF EXISTS vibe_tags,
    DROP COLUMN IF EXISTS type_tags,
    DROP COLUMN IF EXISTS is_recurring,
    DROP COLUMN IF EXISTS recurrence_pattern,
    DROP COLUMN IF EXISTS is_series_instance,
    DROP COLUMN IF EXISTS series_name,
    DROP COLUMN IF EXISTS multi_day_type;

-- Drop legacy vision/copywriter columns from `posters`. These were
-- written exclusively by the deleted enrichment pipeline.
ALTER TABLE posters
    DROP COLUMN IF EXISTS vision_status,
    DROP COLUMN IF EXISTS vision_completed_at,
    DROP COLUMN IF EXISTS vision_model,
    DROP COLUMN IF EXISTS overall_theme,
    DROP COLUMN IF EXISTS visual_style,
    DROP COLUMN IF EXISTS target_audience,
    DROP COLUMN IF EXISTS audience_tags,
    DROP COLUMN IF EXISTS website_url,
    DROP COLUMN IF EXISTS website_source,
    DROP COLUMN IF EXISTS website_content,
    DROP COLUMN IF EXISTS poster_text,
    DROP COLUMN IF EXISTS extracted_text,
    DROP COLUMN IF EXISTS notable_clues,
    DROP COLUMN IF EXISTS enrichment_providers,
    DROP COLUMN IF EXISTS cost_summary,
    DROP COLUMN IF EXISTS compiled_pulse_script,
    DROP COLUMN IF EXISTS perceptual_hash,
    DROP COLUMN IF EXISTS context_doc,
    DROP COLUMN IF EXISTS copywriter_version,
    DROP COLUMN IF EXISTS atmosphere,
    DROP COLUMN IF EXISTS atmosphere_tags,
    DROP COLUMN IF EXISTS word_count,
    DROP COLUMN IF EXISTS ocr_confidence,
    DROP COLUMN IF EXISTS ocr_processing_time,
    DROP COLUMN IF EXISTS ocr_strategy;

-- Tighten the poster_drafts CHECK constraint now that we're certain no
-- row carries the legacy ``processing`` state (Migration 3 swept those).
ALTER TABLE poster_drafts
    DROP CONSTRAINT IF EXISTS poster_drafts_status_check;
ALTER TABLE poster_drafts
    ADD CONSTRAINT poster_drafts_status_check
    CHECK (status IN ('uploading', 'ready', 'failed'));

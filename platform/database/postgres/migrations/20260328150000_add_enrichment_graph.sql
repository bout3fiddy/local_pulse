-- Add additive graph tables for graph-backed enrichment lineage and publication.

CREATE TABLE IF NOT EXISTS public.enrichment_lineages (
    lineage_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    poster_id UUID NOT NULL REFERENCES public.posters(poster_id) ON DELETE CASCADE,
    branch_key TEXT NOT NULL,
    parent_lineage_id UUID REFERENCES public.enrichment_lineages(lineage_id) ON DELETE SET NULL,
    reason TEXT NOT NULL,
    target_spec_hash TEXT NOT NULL,
    target_spec_json JSONB NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'running', 'succeeded', 'failed')),
    absurd_task_id TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TIMESTAMPTZ,
    CONSTRAINT uq_enrichment_lineages_spawn_identity
        UNIQUE (poster_id, branch_key, target_spec_hash)
);

CREATE TABLE IF NOT EXISTS public.enrichment_artifacts (
    artifact_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    producer_lineage_id UUID NOT NULL REFERENCES public.enrichment_lineages(lineage_id) ON DELETE CASCADE,
    step_key TEXT NOT NULL,
    artifact_kind TEXT NOT NULL,
    subject_type TEXT NOT NULL,
    subject_key TEXT NOT NULL,
    step_revision_hash TEXT NOT NULL,
    dependency_fingerprint TEXT NOT NULL,
    quality_state TEXT NOT NULL
        CHECK (quality_state IN ('success', 'filtered', 'empty', 'low_quality', 'failed', 'rejected')),
    source_kind TEXT NOT NULL
        CHECK (source_kind IN ('fresh', 'reused_artifact', 'cache_seed')),
    content_hash TEXT NOT NULL,
    payload_json JSONB NOT NULL,
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_enrichment_artifacts_materialization
        UNIQUE (
            subject_type,
            subject_key,
            step_key,
            step_revision_hash,
            dependency_fingerprint,
            quality_state
        )
);

CREATE TABLE IF NOT EXISTS public.enrichment_step_attempts (
    attempt_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    lineage_id UUID NOT NULL REFERENCES public.enrichment_lineages(lineage_id) ON DELETE CASCADE,
    step_key TEXT NOT NULL,
    subject_type TEXT NOT NULL,
    subject_key TEXT NOT NULL,
    step_revision_hash TEXT NOT NULL,
    dependency_fingerprint TEXT NOT NULL,
    status TEXT NOT NULL
        CHECK (status IN ('running', 'succeeded', 'failed', 'reused')),
    source_kind TEXT
        CHECK (source_kind IN ('fresh', 'reused_artifact', 'cache_seed')),
    source_artifact_id UUID REFERENCES public.enrichment_artifacts(artifact_id),
    artifact_id UUID REFERENCES public.enrichment_artifacts(artifact_id),
    error_code TEXT,
    error_message TEXT,
    error_details JSONB,
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    finished_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS public.enrichment_artifact_edges (
    edge_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    artifact_id UUID NOT NULL REFERENCES public.enrichment_artifacts(artifact_id) ON DELETE CASCADE,
    dependency_artifact_id UUID NOT NULL REFERENCES public.enrichment_artifacts(artifact_id) ON DELETE CASCADE,
    edge_role TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_enrichment_artifact_edges
        UNIQUE (artifact_id, dependency_artifact_id, edge_role)
);

CREATE TABLE IF NOT EXISTS public.enrichment_selections (
    selection_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    poster_id UUID NOT NULL REFERENCES public.posters(poster_id) ON DELETE CASCADE,
    milestone_key TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('current', 'promoted')),
    lineage_id UUID NOT NULL REFERENCES public.enrichment_lineages(lineage_id) ON DELETE CASCADE,
    artifact_id UUID NOT NULL REFERENCES public.enrichment_artifacts(artifact_id) ON DELETE CASCADE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    selected_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    superseded_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS public.enrichment_publications (
    publication_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    poster_id UUID NOT NULL REFERENCES public.posters(poster_id) ON DELETE CASCADE,
    milestone_key TEXT NOT NULL,
    selection_role TEXT NOT NULL CHECK (selection_role IN ('current', 'promoted')),
    lineage_id UUID NOT NULL REFERENCES public.enrichment_lineages(lineage_id) ON DELETE CASCADE,
    source_artifact_id UUID NOT NULL REFERENCES public.enrichment_artifacts(artifact_id) ON DELETE CASCADE,
    idempotency_key TEXT NOT NULL,
    payload_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_enrichment_publications_idempotency UNIQUE (idempotency_key)
);

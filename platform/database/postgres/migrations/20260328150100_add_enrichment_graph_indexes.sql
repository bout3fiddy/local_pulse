-- Indexes for additive enrichment graph tables.

CREATE INDEX IF NOT EXISTS idx_enrichment_lineages_lookup
    ON public.enrichment_lineages (poster_id, branch_key, target_spec_hash);

CREATE INDEX IF NOT EXISTS idx_enrichment_lineages_status
    ON public.enrichment_lineages (status, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_enrichment_step_attempts_materialization
    ON public.enrichment_step_attempts (
        lineage_id,
        step_key,
        subject_type,
        subject_key,
        step_revision_hash,
        dependency_fingerprint
    );

CREATE INDEX IF NOT EXISTS idx_enrichment_step_attempts_artifact
    ON public.enrichment_step_attempts (artifact_id)
    WHERE artifact_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_enrichment_artifacts_reuse
    ON public.enrichment_artifacts (
        subject_type,
        subject_key,
        step_key,
        step_revision_hash,
        dependency_fingerprint,
        quality_state
    );

CREATE INDEX IF NOT EXISTS idx_enrichment_artifacts_lineage
    ON public.enrichment_artifacts (producer_lineage_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_enrichment_artifact_edges_dependency
    ON public.enrichment_artifact_edges (dependency_artifact_id);

CREATE UNIQUE INDEX IF NOT EXISTS idx_enrichment_selections_active_role
    ON public.enrichment_selections (poster_id, milestone_key, role)
    WHERE is_active;

CREATE INDEX IF NOT EXISTS idx_enrichment_selections_lineage
    ON public.enrichment_selections (lineage_id, milestone_key, role);

CREATE INDEX IF NOT EXISTS idx_enrichment_publications_lookup
    ON public.enrichment_publications (poster_id, milestone_key, selection_role, created_at DESC);

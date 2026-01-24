export function buildQualityReport(opts: {
  runId: string;
  imagePath: string;
  vision: any;
  validation: any;
  region: string;
  compiledScript?: string | null;
  contextDoc?: string | null;
  enrichedEntities?: any[] | null;
}): any {
  const missing: string[] = [];
  const warnings: string[] = [];

  if (!opts.vision?.poster_text) missing.push('poster_text');
  if (!Array.isArray(opts.vision?.events) || opts.vision.events.length === 0) missing.push('events');
  if (!Array.isArray(opts.vision?.entities) || opts.vision.entities.length === 0) missing.push('entities');

  if (!opts.compiledScript) missing.push('compiled_pulse_script');
  if (!opts.validation?.valid) missing.push('pulse_validation');
  if (!opts.validation?.search_blob) missing.push('search_blob');

  if (!opts.contextDoc) warnings.push('context_document_missing');
  if (opts.enrichedEntities && opts.enrichedEntities.length === 0) warnings.push('enrichment_empty');

  if (opts.vision?.moderation?.is_safe === false) missing.push('moderation_reject');

  const recommendation = missing.includes('moderation_reject')
    ? 'reject'
    : missing.length > 0
      ? 'review'
      : 'approve';

  return {
    run_id: opts.runId,
    image_path: opts.imagePath,
    created_at: new Date().toISOString(),
    region: opts.region,
    moderation: opts.vision?.moderation ?? { is_safe: true },
    validation: {
      valid: opts.validation?.valid ?? false,
      errors: opts.validation?.errors ?? [],
      search_blob: opts.validation?.search_blob ?? null
    },
    missing_fields: missing,
    warnings,
    recommendation
  };
}

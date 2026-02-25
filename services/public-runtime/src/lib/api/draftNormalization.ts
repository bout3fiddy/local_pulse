import type { Draft } from './drafts';

export const SAFE_FILENAME_FALLBACK = 'upload';
const FILENAME_SEPARATOR_PATTERN = /[\\/]/;
const FILENAME_SANITIZE_PATTERN = /[^a-zA-Z0-9._-]/g;

export function parseMetadataFromBackend(metadata: unknown): Record<string, unknown> | null {
  if (!metadata) return null;
  if (typeof metadata === 'object' && !Array.isArray(metadata)) {
    return metadata as Record<string, unknown>;
  }
  if (typeof metadata === 'string') {
    const trimmed = metadata.trim();
    if (!trimmed || trimmed === '{}') return null;
    try {
      const parsed = JSON.parse(trimmed);
      if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) {
        return parsed as Record<string, unknown>;
      }
    } catch {
      return null;
    }
  }
  return null;
}

export function normalizeDraft(draft: Draft): Draft {
  return {
    ...draft,
    metadata: parseMetadataFromBackend(draft.metadata),
  };
}

export function sanitizeFilename(filename: string): string {
  const base = filename.split(FILENAME_SEPARATOR_PATTERN).pop() ?? SAFE_FILENAME_FALLBACK;
  const sanitized = base.replace(FILENAME_SANITIZE_PATTERN, '');
  if (!sanitized || sanitized === '.' || sanitized === '..') {
    return SAFE_FILENAME_FALLBACK;
  }
  return sanitized;
}

import type { Draft } from './drafts';

export const SAFE_FILENAME_FALLBACK = 'upload';
const FILENAME_SEPARATOR_PATTERN = /[\\/]/;
const FILENAME_SANITIZE_PATTERN = /[^a-zA-Z0-9._-]/g;

export function normalizeDraft(draft: Draft): Draft {
  return { ...draft };
}

export function sanitizeFilename(filename: string): string {
  const base = filename.split(FILENAME_SEPARATOR_PATTERN).pop() ?? SAFE_FILENAME_FALLBACK;
  const sanitized = base.replace(FILENAME_SANITIZE_PATTERN, '');
  if (!sanitized || sanitized === '.' || sanitized === '..') {
    return SAFE_FILENAME_FALLBACK;
  }
  return sanitized;
}

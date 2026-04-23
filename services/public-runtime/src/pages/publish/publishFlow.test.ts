import { describe, expect, it } from 'vitest';
import { ApiError } from '@/lib/api/client';
import { classifyPublishError, toPublishToast } from './publishFlow';

// The wire shape carries `detail.error`, but the compile-time ApiErrorBody
// declares the narrower `detail.code` variant (see publishFlow.ts for the
// note on why). Cast through unknown so tests exercise the real shape.
function buildApiError(body: unknown, status = 400): ApiError {
  return new ApiError('Publish failed', status, body as never);
}

describe('classifyPublishError / toPublishToast', () => {
  it('classifies safety_rejected with explicit reason', () => {
    const err = buildApiError({
      detail: {
        error: 'safety_rejected',
        details: {
          field: 'title',
          reason: 'contains slur',
          explanation: 'We flagged a word.',
        },
      },
    });
    const result = classifyPublishError(err);
    expect(result).toEqual({
      kind: 'safety_rejected',
      field: 'title',
      reason: 'contains slur',
      explanation: 'We flagged a word.',
    });
    expect(toPublishToast(result)).toBe('Rejected: contains slur');
  });

  // Regression: when the server omits `reason`, the toast must fall
  // back to "Rejected: unsafe content" (not "Rejected: unsafe"). The
  // pre-fix code set `reason = 'unsafe'` (truthy) and then tried to
  // fall back via `result.reason || 'unsafe content'` — but the
  // fallback was unreachable, regressing the user-visible string.
  it('falls back to "unsafe content" when the server omits reason', () => {
    const err = buildApiError({
      detail: {
        error: 'safety_rejected',
        details: {},
      },
    });
    const result = classifyPublishError(err);
    expect(result.kind).toBe('safety_rejected');
    expect(toPublishToast(result)).toBe('Rejected: unsafe content');
  });

  it('classifies duplicate_event with poster_id', () => {
    const err = buildApiError({
      detail: {
        error: 'duplicate_event',
        details: { poster_id: 'abc123' },
      },
    });
    const result = classifyPublishError(err);
    expect(result).toEqual({ kind: 'duplicate_event', posterId: 'abc123' });
    expect(toPublishToast(result)).toBe('Duplicate of an existing event (poster abc123).');
  });

  it('classifies unknown failures as generic', () => {
    expect(classifyPublishError(new Error('boom'))).toEqual({ kind: 'generic' });
    expect(toPublishToast({ kind: 'generic' })).toBe('Publish failed');
  });
});

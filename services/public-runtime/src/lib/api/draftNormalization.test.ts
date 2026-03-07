import { describe, expect, it } from 'vitest';
import {
  normalizeDraft,
  sanitizeFilename,
} from './draftNormalization';
import type { Draft } from './drafts';

function createDraft(overrides: Partial<Draft> = {}): Draft {
  return {
    id: 'draft-1',
    user_email: 'user@example.com',
    urls: null,
    ticket_url: null,
    location_hint: null,
    extra_context: null,
    status: 'ready',
    error_message: null,
    metadata: null,
    created_at: '',
    updated_at: '',
    ...overrides,
  } as Draft;
}

describe('draftNormalization', () => {
  it('returns a shallow copy of the draft', () => {
    const draft = createDraft({ metadata: { poster_id: 'poster-3' } });
    const normalized = normalizeDraft(draft);
    expect(normalized).toEqual(draft);
    expect(normalized).not.toBe(draft);
  });

  it('sanitizes filenames and protects fallback edge cases', () => {
    expect(sanitizeFilename('folder\\my-File.png')).toBe('my-File.png');
    expect(sanitizeFilename('../../bad*name?.jpg')).toBe('badname.jpg');
    expect(sanitizeFilename('..')).toBe('upload');
  });
});

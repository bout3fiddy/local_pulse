import { describe, expect, it } from 'vitest';
import {
  normalizeDraft,
  parseMetadataFromBackend,
  sanitizeFilename,
} from './draftNormalization';
import type { Draft } from './drafts';

function createDraft(overrides: (Omit<Partial<Draft>, 'metadata'> & { metadata?: unknown }) = {}): Draft {
  return {
    id: 'draft-1',
    user_email: 'user@example.com',
    image_storage_path: null,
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
  it('parses metadata object payloads', () => {
    expect(parseMetadataFromBackend({ poster_id: 'poster-1' })).toEqual({ poster_id: 'poster-1' });
  });

  it('parses metadata string payloads and handles invalid strings', () => {
    expect(parseMetadataFromBackend('{"poster_id":"poster-2"}')).toEqual({ poster_id: 'poster-2' });
    expect(parseMetadataFromBackend('{}')).toBeNull();
    expect(parseMetadataFromBackend('not-json')).toBeNull();
  });

  it('normalizes draft metadata through parse boundary', () => {
    const draft = createDraft({ metadata: '{"poster_id":"poster-3"}' });
    expect(normalizeDraft(draft).metadata).toEqual({ poster_id: 'poster-3' });
  });

  it('sanitizes filenames and protects fallback edge cases', () => {
    expect(sanitizeFilename('folder\\my-File.png')).toBe('my-File.png');
    expect(sanitizeFilename('../../bad*name?.jpg')).toBe('badname.jpg');
    expect(sanitizeFilename('..')).toBe('upload');
  });
});

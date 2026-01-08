import { describe, expect, it } from 'vitest';
import { getUrlHash, isAuthCallbackHash } from './eventSlug';

describe('eventSlug', () => {
  it('ignores auth callback hashes', () => {
    const originalHash = window.location.hash;
    window.location.hash = '#access_token=token&token_type=bearer';

    expect(getUrlHash()).toBe('');

    window.location.hash = originalHash;
  });

  it('returns event hashes as-is', () => {
    const originalHash = window.location.hash;
    window.location.hash = '#amsterdam-show--123e4567-e89b-12d3-a456-426614174000';

    expect(getUrlHash()).toBe('amsterdam-show--123e4567-e89b-12d3-a456-426614174000');

    window.location.hash = originalHash;
  });

  it('detects auth hash markers', () => {
    expect(isAuthCallbackHash('access_token=token')).toBe(true);
    expect(isAuthCallbackHash('slug--123e4567-e89b-12d3-a456-426614174000')).toBe(false);
  });
});

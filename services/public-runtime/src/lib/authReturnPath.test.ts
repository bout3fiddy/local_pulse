import { describe, expect, it } from 'vitest';
import { normalizeAuthReturnPath } from './authReturnPath';

describe('normalizeAuthReturnPath', () => {
  it('preserves supported public app routes', () => {
    expect(normalizeAuthReturnPath('/events/amsterdam/e/show--poster-1?tab=details')).toBe(
      '/events/amsterdam/e/show--poster-1?tab=details',
    );
    expect(normalizeAuthReturnPath('/cities/amsterdam/')).toBe('/cities/amsterdam/');
    expect(normalizeAuthReturnPath('/privacy/')).toBe('/privacy/');
    expect(normalizeAuthReturnPath('/terms/?from=footer')).toBe('/terms/?from=footer');
    expect(normalizeAuthReturnPath('/?upload=1')).toBe('/?upload=1');
  });

  it('falls back for non-routable internal paths', () => {
    expect(normalizeAuthReturnPath('/api/drafts')).toBe('/');
    expect(normalizeAuthReturnPath('/admin')).toBe('/');
    expect(normalizeAuthReturnPath('/events')).toBe('/');
  });

  it('rejects malformed and external redirects', () => {
    expect(normalizeAuthReturnPath('https://evil.com')).toBe('/');
    expect(normalizeAuthReturnPath('//evil.com')).toBe('/');
    expect(normalizeAuthReturnPath('not-a-path')).toBe('/');
  });
});

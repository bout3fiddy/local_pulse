import { describe, expect, it } from 'vitest';
import { buildServiceWorkerPath } from './serviceWorkerPath';

describe('buildServiceWorkerPath', () => {
  it('adds the build id as a cache-busting query param', () => {
    expect(buildServiceWorkerPath('deploy-123')).toBe('/sw.js?build=deploy-123');
  });

  it('encodes unsafe build ids', () => {
    expect(buildServiceWorkerPath('2026-03-21T09:00:00Z/italy')).toBe(
      '/sw.js?build=2026-03-21T09%3A00%3A00Z%2Fitaly',
    );
  });

  it('falls back to the bare service worker path when build id is empty', () => {
    expect(buildServiceWorkerPath('   ')).toBe('/sw.js');
  });
});

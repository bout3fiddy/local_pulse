import { describe, expect, it } from 'vitest';
import type { PrefetchConnectionInfo } from './network';
import { shouldPrefetch } from './network';

const CONNECTION_SAVE_DATA: PrefetchConnectionInfo = {
  saveData: true,
  effectiveType: '4g',
};
const CONNECTION_SLOW: PrefetchConnectionInfo = {
  saveData: false,
  effectiveType: '2g',
};
const CONNECTION_FAST: PrefetchConnectionInfo = {
  saveData: false,
  effectiveType: '4g',
};

describe('shouldPrefetch', () => {
  it('returns false when Save-Data is enabled', () => {
    expect(shouldPrefetch(CONNECTION_SAVE_DATA)).toBe(false);
  });

  it('returns false on slow connections', () => {
    expect(shouldPrefetch(CONNECTION_SLOW)).toBe(false);
  });

  it('returns true on fast connections', () => {
    expect(shouldPrefetch(CONNECTION_FAST)).toBe(true);
  });

  it('defaults to true when connection is unavailable', () => {
    expect(shouldPrefetch(null)).toBe(true);
  });
});

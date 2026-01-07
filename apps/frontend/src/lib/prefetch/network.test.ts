import { describe, expect, it, vi, afterEach } from 'vitest';
import type { PrefetchConnectionInfo } from './network';
import { getNavigatorConnection, shouldPrefetch } from './network';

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

describe('getNavigatorConnection', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('returns connection info when navigator.connection exists', () => {
    vi.stubGlobal('navigator', {
      connection: { saveData: true, effectiveType: '3g' },
    });

    expect(getNavigatorConnection()).toEqual({ saveData: true, effectiveType: '3g' });
  });

  it('prefers vendor-prefixed connections when available', () => {
    vi.stubGlobal('navigator', {
      mozConnection: { saveData: false, effectiveType: '4g' },
    });

    expect(getNavigatorConnection()).toEqual({ saveData: false, effectiveType: '4g' });
  });

  it('returns null when no connection info is present', () => {
    vi.stubGlobal('navigator', {});

    expect(getNavigatorConnection()).toBeNull();
  });
});

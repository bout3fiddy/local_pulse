import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
  buildConsentPreferences,
  readConsentPreferences,
  writeConsentPreferences,
  getOrCreateAnonId,
} from './consent';

describe('consent utilities', () => {
  const mockAnonId = 'anon-123';

  beforeEach(() => {
    localStorage.clear();
    if (!globalThis.crypto) {
      Object.defineProperty(globalThis, 'crypto', {
        value: { randomUUID: () => mockAnonId },
        configurable: true,
      });
    } else {
      vi.spyOn(globalThis.crypto, 'randomUUID').mockReturnValue(mockAnonId);
    }
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('builds consent preferences with required fields', () => {
    const preferences = buildConsentPreferences(true, false);

    expect(preferences.essential).toBe(true);
    expect(preferences.analytics).toBe(true);
    expect(preferences.location).toBe(false);
    expect(preferences.version).toBe(1);
    expect(preferences.timestamp).toMatch(/\d{4}-\d{2}-\d{2}T/);
  });

  it('writes and reads consent preferences', () => {
    const preferences = buildConsentPreferences(false, true);
    writeConsentPreferences(preferences);

    const stored = readConsentPreferences();
    expect(stored).toEqual(preferences);
  });

  it('creates anon id only when analytics consent is granted', () => {
    const withoutAnalytics = buildConsentPreferences(false, false);
    writeConsentPreferences(withoutAnalytics);

    expect(getOrCreateAnonId(withoutAnalytics)).toBeNull();

    const withAnalytics = buildConsentPreferences(true, false);
    writeConsentPreferences(withAnalytics);

    const first = getOrCreateAnonId(withAnalytics);
    const second = getOrCreateAnonId(withAnalytics);

    expect(first).toBe(mockAnonId);
    expect(second).toBe(mockAnonId);
  });
});

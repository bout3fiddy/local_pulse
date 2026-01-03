import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
  buildConsentPreferences,
  readConsentPreferences,
  writeConsentPreferences,
  getOrCreateAnonId,
  resolveAnalyticsLevel,
  shouldTrackBaselineAnalytics,
  shouldTrackFullAnalytics,
} from './consent';

describe('consent utilities', () => {
  const mockAnonId = 'a1b2c3d4-e5f6-7890-abcd-ef1234567890';

  beforeEach(() => {
    localStorage.clear();
    if (!globalThis.crypto) {
      Object.defineProperty(globalThis, 'crypto', {
        value: { randomUUID: () => mockAnonId },
        configurable: true,
      });
    } else {
      vi.spyOn(globalThis.crypto, 'randomUUID').mockReturnValue(mockAnonId as `${string}-${string}-${string}-${string}-${string}`);
    }
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('builds consent preferences with required fields', () => {
    const preferences = buildConsentPreferences('full', false);

    expect(preferences.essential).toBe(true);
    expect(preferences.analytics).toBe('full');
    expect(preferences.location).toBe(false);
    expect(preferences.version).toBe(2);
    expect(preferences.timestamp).toMatch(/\d{4}-\d{2}-\d{2}T/);
  });

  it('writes and reads consent preferences', () => {
    const preferences = buildConsentPreferences('minimal', true);
    writeConsentPreferences(preferences);

    const stored = readConsentPreferences();
    expect(stored).toEqual(preferences);
  });

  it('migrates legacy consent preferences to v2', () => {
    const legacy = {
      version: 1,
      timestamp: new Date().toISOString(),
      essential: true,
      analytics: true,
      location: true,
    };
    localStorage.setItem('localpulse.consent.v1', JSON.stringify(legacy));

    const stored = readConsentPreferences();

    expect(stored?.version).toBe(2);
    expect(stored?.analytics).toBe('full');
    expect(stored?.location).toBe(true);
  });

  it('creates anon id only when analytics consent is granted', () => {
    const withoutAnalytics = buildConsentPreferences('none', false);
    writeConsentPreferences(withoutAnalytics);

    expect(getOrCreateAnonId(withoutAnalytics)).toBeNull();

    const withAnalytics = buildConsentPreferences('full', false);
    writeConsentPreferences(withAnalytics);

    const first = getOrCreateAnonId(withAnalytics);
    const second = getOrCreateAnonId(withAnalytics);

    expect(first).toBe('a1b2c3d4-e5f6-7890-abcd-ef1234567890');
    expect(second).toBe('a1b2c3d4-e5f6-7890-abcd-ef1234567890');
  });

  it('defaults to minimal analytics when no preferences are stored', () => {
    expect(resolveAnalyticsLevel(null)).toBe('minimal');
    expect(shouldTrackBaselineAnalytics(null)).toBe(true);
    expect(shouldTrackFullAnalytics(null)).toBe(false);
  });

  it('returns cleared anon id when downgrading from full analytics', () => {
    const storedAnonId = 'stored-anon-id-12345';
    localStorage.setItem(
      'localpulse.anon-id',
      JSON.stringify({ id: storedAnonId, created_at: new Date().toISOString() })
    );

    const minimalConsent = buildConsentPreferences('minimal', false);
    const clearedId = writeConsentPreferences(minimalConsent);

    expect(clearedId).toBe(storedAnonId);
    expect(localStorage.getItem('localpulse.anon-id')).toBeNull();
  });

  it('returns null when staying on full analytics', () => {
    const storedAnonId = 'stored-anon-id-12345';
    localStorage.setItem(
      'localpulse.anon-id',
      JSON.stringify({ id: storedAnonId, created_at: new Date().toISOString() })
    );

    const fullConsent = buildConsentPreferences('full', false);
    const clearedId = writeConsentPreferences(fullConsent);

    expect(clearedId).toBeNull();
    expect(localStorage.getItem('localpulse.anon-id')).not.toBeNull();
  });

  it('returns null when no anon id was stored before downgrading', () => {
    const minimalConsent = buildConsentPreferences('none', false);
    const clearedId = writeConsentPreferences(minimalConsent);

    expect(clearedId).toBeNull();
  });
});

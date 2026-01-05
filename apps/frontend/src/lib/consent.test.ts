import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
  buildConsentPreferences,
  clearConsentPreferences,
  getOrCreateAnonId,
  loadConsentPreferences,
  readConsentPreferences,
  resolveAnalyticsLevel,
  shouldTrackBaselineAnalytics,
  shouldTrackFullAnalytics,
  writeConsentPreferences,
} from './consent';
import type { ConsentPreferences } from './consentTypes';

const mockFetchConsentStatus = vi.fn();
const mockUpdateConsentPreferences = vi.fn();

vi.mock('@/lib/api/consent', () => ({
  fetchConsentStatus: (...args: unknown[]) => mockFetchConsentStatus(...args),
  updateConsentPreferences: (...args: unknown[]) => mockUpdateConsentPreferences(...args),
}));

describe('consent utilities', () => {
  const mockAnonId = 'a1b2c3d4-e5f6-7890-abcd-ef1234567890';

  beforeEach(() => {
    localStorage.clear();
    clearConsentPreferences();
    mockFetchConsentStatus.mockReset();
    mockUpdateConsentPreferences.mockReset();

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

  it('loads consent preferences from the API and caches them', async () => {
    const preferences = buildConsentPreferences('minimal', true);
    mockFetchConsentStatus.mockResolvedValue({ preferences });

    const stored = await loadConsentPreferences();

    expect(stored).toEqual(preferences);
    expect(readConsentPreferences()).toEqual(preferences);
  });

  it('returns null when no consent preferences exist', async () => {
    mockFetchConsentStatus.mockResolvedValue({ preferences: null });

    const stored = await loadConsentPreferences();

    expect(stored).toBeNull();
    expect(readConsentPreferences()).toBeNull();
  });

  it('writes consent preferences via the API', async () => {
    const preferences = buildConsentPreferences('minimal', true);
    mockUpdateConsentPreferences.mockResolvedValue({ preferences });

    const cleared = await writeConsentPreferences(preferences);

    expect(cleared).toBeNull();
    expect(readConsentPreferences()).toEqual(preferences);
    expect(mockUpdateConsentPreferences).toHaveBeenCalledWith({
      analytics: 'minimal',
      location: true,
    });
  });

  it('creates anon id only when analytics consent is granted', () => {
    const withoutAnalytics = buildConsentPreferences('none', false);

    expect(getOrCreateAnonId(withoutAnalytics)).toBeNull();

    const withAnalytics = buildConsentPreferences('full', false);

    const first = getOrCreateAnonId(withAnalytics);
    const second = getOrCreateAnonId(withAnalytics);

    expect(first).toBe('a1b2c3d4-e5f6-7890-abcd-ef1234567890');
    expect(second).toBe('a1b2c3d4-e5f6-7890-abcd-ef1234567890');
  });

  it('defaults to no analytics when preferences are missing', () => {
    expect(resolveAnalyticsLevel(null)).toBe('none');
    expect(shouldTrackBaselineAnalytics(null)).toBe(false);
    expect(shouldTrackFullAnalytics(null)).toBe(false);
  });

  it('returns cleared anon id when downgrading from full analytics', async () => {
    const storedAnonId = 'stored-anon-id-12345';
    localStorage.setItem(
      'localpulse.anon-id',
      JSON.stringify({ id: storedAnonId, created_at: new Date().toISOString() })
    );

    const minimalConsent = buildConsentPreferences('minimal', false);
    mockUpdateConsentPreferences.mockResolvedValue({ preferences: minimalConsent });

    const clearedId = await writeConsentPreferences(minimalConsent);

    expect(clearedId).toBe(storedAnonId);
    expect(localStorage.getItem('localpulse.anon-id')).toBeNull();
  });

  it('returns null when staying on full analytics', async () => {
    const storedAnonId = 'stored-anon-id-12345';
    localStorage.setItem(
      'localpulse.anon-id',
      JSON.stringify({ id: storedAnonId, created_at: new Date().toISOString() })
    );

    const fullConsent = buildConsentPreferences('full', false);
    mockUpdateConsentPreferences.mockResolvedValue({ preferences: fullConsent });

    const clearedId = await writeConsentPreferences(fullConsent);

    expect(clearedId).toBeNull();
    expect(localStorage.getItem('localpulse.anon-id')).not.toBeNull();
  });

  it('returns null when no anon id was stored before downgrading', async () => {
    const minimalConsent = buildConsentPreferences('none', false);
    mockUpdateConsentPreferences.mockResolvedValue({ preferences: minimalConsent });

    const clearedId = await writeConsentPreferences(minimalConsent);

    expect(clearedId).toBeNull();
  });

  it('keeps cached consent up to date after writes', async () => {
    const initial: ConsentPreferences = buildConsentPreferences('full', true);
    mockUpdateConsentPreferences.mockResolvedValue({ preferences: initial });

    await writeConsentPreferences(initial);

    const updated = buildConsentPreferences('none', false);
    mockUpdateConsentPreferences.mockResolvedValue({ preferences: updated });

    await writeConsentPreferences(updated);

    expect(readConsentPreferences()).toEqual(updated);
  });
});

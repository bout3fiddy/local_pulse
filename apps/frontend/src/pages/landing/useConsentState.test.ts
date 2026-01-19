import { createRoot } from 'solid-js';
import type { AnalyticsLevel, ConsentPreferences } from '@/lib/consentTypes';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { useConsentState } from './useConsentState';

const CONSENT_TIMESTAMP = '2025-01-01T00:00:00.000Z';
const buildConsentPreferencesMock = vi.hoisted(() =>
  vi.fn(
    (analytics: AnalyticsLevel): ConsentPreferences => ({
      version: 2,
      timestamp: CONSENT_TIMESTAMP,
      essential: true,
      analytics,
    })
  )
);
const makeConsent = (analytics: AnalyticsLevel): ConsentPreferences => ({
  version: 2,
  timestamp: CONSENT_TIMESTAMP,
  essential: true,
  analytics,
});
const loadConsentPreferencesMock = vi.hoisted(() => vi.fn());
const writeConsentPreferencesMock = vi.hoisted(() => vi.fn());
const clearAnonIdMock = vi.hoisted(() => vi.fn());
const deleteAnalyticsDataMock = vi.hoisted(() => vi.fn());
const showErrorMock = vi.hoisted(() => vi.fn());
const showSuccessMock = vi.hoisted(() => vi.fn());
const syncGaConsentMock = vi.hoisted(() => vi.fn());

vi.mock('@/lib/consent', () => ({
  buildConsentPreferences: (analytics: AnalyticsLevel) => buildConsentPreferencesMock(analytics),
  loadConsentPreferences: () => loadConsentPreferencesMock(),
  writeConsentPreferences: (prefs: ConsentPreferences) => writeConsentPreferencesMock(prefs),
  clearAnonId: () => clearAnonIdMock(),
}));

vi.mock('@/lib/telemetry', () => ({
  deleteAnalyticsData: (anonId?: string) => deleteAnalyticsDataMock(anonId),
}));

vi.mock('@/lib/ga4', () => ({
  syncGaConsent: (prefs: ConsentPreferences | null) => syncGaConsentMock(prefs),
}));

vi.mock('@/stores/toast', () => ({
  showError: (message: string) => showErrorMock(message),
  showSuccess: (message: string) => showSuccessMock(message),
}));

const flushPromises = async () => {
  await Promise.resolve();
  await Promise.resolve();
};

describe('useConsentState', () => {
  beforeEach(() => {
    buildConsentPreferencesMock.mockClear();
    loadConsentPreferencesMock.mockReset();
    writeConsentPreferencesMock.mockReset();
    clearAnonIdMock.mockClear();
    deleteAnalyticsDataMock.mockReset();
    showErrorMock.mockClear();
    showSuccessMock.mockClear();
    syncGaConsentMock.mockClear();
    loadConsentPreferencesMock.mockResolvedValue(null);
    writeConsentPreferencesMock.mockResolvedValue(null);
    deleteAnalyticsDataMock.mockResolvedValue(undefined);
  });

  it('hydrates stored preferences without showing the banner', async () => {
    loadConsentPreferencesMock.mockResolvedValueOnce(makeConsent('full'));
    let state!: ReturnType<typeof useConsentState>;
    let dispose = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      state = useConsentState();
    });

    await flushPromises();

    expect(state.consentPreferences()?.analytics).toBe('full');
    expect(state.showConsentBanner()).toBe(false);
    expect(syncGaConsentMock).toHaveBeenCalledWith(makeConsent('full'));

    dispose();
  });

  it('shows banner on load failure', async () => {
    loadConsentPreferencesMock.mockRejectedValueOnce(new Error('boom'));
    let state!: ReturnType<typeof useConsentState>;
    let dispose = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      state = useConsentState();
    });

    await flushPromises();

    expect(showErrorMock).toHaveBeenCalled();
    expect(state.showConsentBanner()).toBe(true);
    expect(syncGaConsentMock).toHaveBeenCalledWith(null);

    dispose();
  });

  it('saves consent and clears modal/banner', async () => {
    writeConsentPreferencesMock.mockResolvedValueOnce('anon-1');
    let state!: ReturnType<typeof useConsentState>;
    let dispose = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      state = useConsentState();
    });

    state.handleConsentOpenChange(true);
    state.handleConsentSave(makeConsent('none'));

    await flushPromises();

    expect(buildConsentPreferencesMock).toHaveBeenCalledWith('none');
    expect(writeConsentPreferencesMock).toHaveBeenCalledWith(makeConsent('none'));
    expect(deleteAnalyticsDataMock).toHaveBeenCalledWith('anon-1');
    expect(state.showConsentModal()).toBe(false);
    expect(state.showConsentBanner()).toBe(false);
    expect(syncGaConsentMock).toHaveBeenCalledWith(makeConsent('none'));

    dispose();
  });

  it('supports modal open and quick consent actions', async () => {
    let state!: ReturnType<typeof useConsentState>;
    let dispose = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      state = useConsentState();
    });

    state.openConsentModal();
    expect(state.showConsentModal()).toBe(true);

    state.acceptAll();
    await flushPromises();
    expect(buildConsentPreferencesMock).toHaveBeenCalledWith('full');

    state.rejectAll();
    await flushPromises();
    expect(buildConsentPreferencesMock).toHaveBeenCalledWith('none');

    state.enableRicher();
    await flushPromises();
    expect(buildConsentPreferencesMock).toHaveBeenCalledWith('full');

    state.optOut();
    await flushPromises();
    expect(buildConsentPreferencesMock).toHaveBeenCalledWith('none');

    dispose();
  });

  it('deletes analytics data and reports success', async () => {
    let state!: ReturnType<typeof useConsentState>;
    let dispose = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      state = useConsentState();
    });

    await state.deleteAnalytics();

    expect(deleteAnalyticsDataMock).toHaveBeenCalled();
    expect(clearAnonIdMock).toHaveBeenCalled();
    expect(showSuccessMock).toHaveBeenCalledWith('Analytics data deleted');

    dispose();
  });

  it('reports errors when deleting analytics', async () => {
    deleteAnalyticsDataMock.mockRejectedValueOnce(new Error('boom'));
    let state!: ReturnType<typeof useConsentState>;
    let dispose = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      state = useConsentState();
    });

    await state.deleteAnalytics();

    expect(showErrorMock).toHaveBeenCalled();

    dispose();
  });
});

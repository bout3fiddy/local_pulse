import { beforeEach, describe, expect, it, vi } from 'vitest';
import {
  buildConsentPreferences,
  clearConsentPreferences,
  loadConsentPreferences,
  readConsentPreferences,
  writeConsentPreferences,
} from '@/lib/consent';

const mockFetchConsentStatus = vi.fn();
const mockUpdateConsentPreferences = vi.fn();

vi.mock('@/lib/api/consent', () => ({
  fetchConsentStatus: (...args: unknown[]) => mockFetchConsentStatus(...args),
  updateConsentPreferences: (...args: unknown[]) => mockUpdateConsentPreferences(...args),
}));

describe('consent compliance', () => {
  beforeEach(() => {
    localStorage.clear();
    clearConsentPreferences();
    mockFetchConsentStatus.mockReset();
    mockUpdateConsentPreferences.mockReset();
  });

  it('ignores localStorage consent values and relies on the consent API', async () => {
    localStorage.setItem(
      'localpulse.consent.v1',
      JSON.stringify({ analytics: 'full', location: true })
    );
    mockFetchConsentStatus.mockResolvedValue({ preferences: null });

    await loadConsentPreferences();

    expect(readConsentPreferences()).toBeNull();
  });

  it('stores consent through the API without writing consent to localStorage', async () => {
    const setItemSpy = vi.spyOn(Storage.prototype, 'setItem');
    const preferences = buildConsentPreferences('minimal', false);
    mockUpdateConsentPreferences.mockResolvedValue({ preferences });

    await writeConsentPreferences(preferences);

    expect(mockUpdateConsentPreferences).toHaveBeenCalledWith({
      analytics: 'minimal',
      location: false,
    });
    expect(setItemSpy).not.toHaveBeenCalledWith(
      'localpulse.consent.v1',
      expect.any(String)
    );
    setItemSpy.mockRestore();
  });
});

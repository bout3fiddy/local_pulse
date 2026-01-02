import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { submitSearchTelemetry } from './telemetry';
import type { ConsentPreferences } from './consent';

const mockTrackSearchTelemetry = vi.fn().mockResolvedValue(undefined);

vi.mock('@/lib/api', () => ({
  trackSearchTelemetry: (...args: unknown[]) => mockTrackSearchTelemetry(...args),
}));

vi.mock('@/stores/auth', () => ({
  getAccessToken: () => null,
}));

describe('submitSearchTelemetry', () => {
  const baseConsent: ConsentPreferences = {
    version: 1,
    timestamp: new Date().toISOString(),
    essential: true,
    analytics: true,
    location: false,
  };

  beforeEach(() => {
    mockTrackSearchTelemetry.mockReset();
    localStorage.clear();

    if (!globalThis.crypto) {
      Object.defineProperty(globalThis, 'crypto', {
        value: { randomUUID: () => 'anon-123' },
        configurable: true,
      });
    } else {
      vi.spyOn(globalThis.crypto, 'randomUUID').mockReturnValue('anon-123');
    }
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('skips telemetry when analytics is not allowed', async () => {
    await submitSearchTelemetry(
      {
        query: 'jazz',
        resultsCount: 2,
        status: 'success',
      },
      null
    );

    expect(mockTrackSearchTelemetry).not.toHaveBeenCalled();
  });

  it('submits telemetry when analytics is allowed', async () => {
    await submitSearchTelemetry(
      {
        query: 'design',
        resultsCount: 3,
        status: 'success',
      },
      baseConsent
    );

    expect(mockTrackSearchTelemetry).toHaveBeenCalledTimes(1);
    expect(mockTrackSearchTelemetry).toHaveBeenCalledWith(
      expect.objectContaining({
        query: 'design',
        results_count: 3,
        status: 'success',
        anon_id: 'anon-123',
      }),
      undefined
    );
  });
});

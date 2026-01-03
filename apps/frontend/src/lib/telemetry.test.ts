import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { deleteAnalyticsData, submitAuthCompletedTelemetry, submitSearchTelemetry } from './telemetry';
import type { ConsentPreferences } from './consent';

const mockTrackProductTelemetry = vi.fn().mockResolvedValue(undefined);
const mockDeleteTelemetry = vi.fn().mockResolvedValue(undefined);

vi.mock('@/lib/api', () => ({
  trackProductTelemetry: (...args: unknown[]) => mockTrackProductTelemetry(...args),
  deleteTelemetry: (...args: unknown[]) => mockDeleteTelemetry(...args),
}));

describe('submitSearchTelemetry', () => {
  const baseConsent: ConsentPreferences = {
    version: 2,
    timestamp: new Date().toISOString(),
    essential: true,
    analytics: 'full',
    location: false,
  };

  beforeEach(() => {
    mockTrackProductTelemetry.mockReset();
    mockDeleteTelemetry.mockReset();
    localStorage.clear();

    const mockUUID = 'a1b2c3d4-e5f6-7890-abcd-ef1234567890';
    if (!globalThis.crypto) {
      Object.defineProperty(globalThis, 'crypto', {
        value: { randomUUID: () => mockUUID },
        configurable: true,
      });
    } else {
      vi.spyOn(globalThis.crypto, 'randomUUID').mockReturnValue(mockUUID as `${string}-${string}-${string}-${string}-${string}`);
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
      { ...baseConsent, analytics: 'none' }
    );

    expect(mockTrackProductTelemetry).not.toHaveBeenCalled();
  });

  it('submits baseline telemetry when no consent is stored', async () => {
    await submitSearchTelemetry(
      {
        query: 'design',
        resultsCount: 3,
        status: 'success',
      },
      null
    );

    expect(mockTrackProductTelemetry).toHaveBeenCalledTimes(1);
    expect(mockTrackProductTelemetry).toHaveBeenCalledWith(
      expect.objectContaining({
        event_name: 'search_submitted',
        route: '/',
      })
    );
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

    expect(mockTrackProductTelemetry).toHaveBeenCalledTimes(1);
    expect(mockTrackProductTelemetry).toHaveBeenCalledWith(
      expect.objectContaining({
        event_name: 'search_submitted',
        anon_id: 'a1b2c3d4-e5f6-7890-abcd-ef1234567890',
        query: 'design',
        results_count: 3,
        status: 'success',
      }),
    );
  });

  it('submits auth completed telemetry when analytics is allowed', async () => {
    await submitAuthCompletedTelemetry('google', baseConsent);

    expect(mockTrackProductTelemetry).toHaveBeenCalledWith(
      expect.objectContaining({
        event_name: 'auth_completed',
        anon_id: 'a1b2c3d4-e5f6-7890-abcd-ef1234567890',
        event_properties: { provider: 'google' },
      })
    );
  });

  it('deletes analytics data using the stored anon id', async () => {
    localStorage.setItem(
      'localpulse.anon-id',
      JSON.stringify({
        id: 'a1b2c3d4-e5f6-7890-abcd-ef1234567890',
        created_at: new Date().toISOString(),
      })
    );

    await deleteAnalyticsData();

    expect(mockDeleteTelemetry).toHaveBeenCalledWith({
      anon_id: 'a1b2c3d4-e5f6-7890-abcd-ef1234567890',
    });
  });

  it('deletes analytics data using provided anon id override', async () => {
    const overrideId = 'override-1234-5678-90ab-cdef12345678';

    await deleteAnalyticsData(overrideId);

    expect(mockDeleteTelemetry).toHaveBeenCalledWith({
      anon_id: overrideId,
    });
  });

  it('prefers anon id override over stored id', async () => {
    localStorage.setItem(
      'localpulse.anon-id',
      JSON.stringify({
        id: 'stored-id-should-not-be-used',
        created_at: new Date().toISOString(),
      })
    );
    const overrideId = 'override-id-should-be-used';

    await deleteAnalyticsData(overrideId);

    expect(mockDeleteTelemetry).toHaveBeenCalledWith({
      anon_id: overrideId,
    });
  });
});

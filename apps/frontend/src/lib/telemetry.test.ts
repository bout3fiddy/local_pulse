import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { deleteAnalyticsData, submitAuthCompletedTelemetry, submitSearchTelemetry } from './telemetry';
import type { ConsentPreferences } from './consent';

const mockTrackProductTelemetry = vi.fn().mockResolvedValue(undefined);
const mockDeleteTelemetry = vi.fn().mockResolvedValue(undefined);
const mockRequestLocationSnapshot = vi.fn().mockResolvedValue({
  latitude: 40.7128,
  longitude: -74.006,
  accuracy: 25,
  timestamp: new Date().toISOString(),
});

vi.mock('@/lib/api', () => ({
  trackProductTelemetry: (...args: unknown[]) => mockTrackProductTelemetry(...args),
  deleteTelemetry: (...args: unknown[]) => mockDeleteTelemetry(...args),
}));

vi.mock('@/lib/location', () => ({
  requestLocationSnapshot: () => mockRequestLocationSnapshot(),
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
    mockRequestLocationSnapshot.mockClear();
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

  it('skips telemetry when consent is missing', async () => {
    await submitSearchTelemetry(
      {
        query: 'design',
        resultsCount: 3,
        status: 'success',
      },
      null
    );

    expect(mockTrackProductTelemetry).not.toHaveBeenCalled();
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

  it('skips location collection when allowLocation is false', async () => {
    await submitSearchTelemetry(
      {
        query: 'near me',
        resultsCount: 1,
        status: 'success',
      },
      { ...baseConsent, location: true }
    );

    expect(mockRequestLocationSnapshot).not.toHaveBeenCalled();
  });

  it('collects location when allowLocation is true and consent allows', async () => {
    await submitSearchTelemetry(
      {
        query: 'near me',
        resultsCount: 1,
        status: 'success',
      },
      { ...baseConsent, location: true },
      true
    );

    expect(mockRequestLocationSnapshot).toHaveBeenCalledTimes(1);
    const payload = mockTrackProductTelemetry.mock.calls[0]?.[0];
    expect(payload).toBeTruthy();
    expect(payload).toHaveProperty('location');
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

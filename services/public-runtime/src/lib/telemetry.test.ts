import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
  buildFullTelemetryContext,
  buildTelemetryPayload,
  deleteAnalyticsData,
  resolveTelemetryRoute,
  submitAuthCompletedTelemetry,
  submitSearchTelemetry,
  TELEMETRY_EVENT_NAMES,
} from './telemetry';
import type { ConsentPreferences } from './consent';

const mockTrackProductTelemetry = vi.fn().mockResolvedValue(undefined);
const mockDeleteTelemetry = vi.fn().mockResolvedValue(undefined);

vi.mock('@/lib/api', () => ({
  trackProductTelemetry: (...args: unknown[]) => mockTrackProductTelemetry(...args),
  deleteTelemetry: (...args: unknown[]) => mockDeleteTelemetry(...args),
}));

// ---------------------------------------------------------------------------
// Context tests (merged from telemetryContext.test.ts)
// ---------------------------------------------------------------------------

function setViewportWidth(width: number): void {
  Object.defineProperty(window, 'innerWidth', {
    configurable: true,
    value: width,
  });
}

describe('resolveTelemetryRoute', () => {
  afterEach(() => {
    window.history.replaceState({}, '', '/');
  });

  it('prefers explicit route overrides and preserves empty-string overrides', () => {
    expect(resolveTelemetryRoute('/explicit-route')).toBe('/explicit-route');
    expect(resolveTelemetryRoute('')).toBe('');
  });

  it('falls back to pathname and hash when no route override is provided', () => {
    window.history.replaceState({}, '', '/events?utm_source=test#details');
    expect(resolveTelemetryRoute()).toBe('/events#details');
    expect(resolveTelemetryRoute(null)).toBe('/events#details');
  });
});

describe('buildFullTelemetryContext', () => {
  afterEach(() => {
    window.history.replaceState({}, '', '/');
  });

  it('extracts UTM parameters with null defaults for missing keys', () => {
    window.history.replaceState(
      {},
      '',
      '/events?utm_source=instagram&utm_campaign=spring-launch',
    );

    const context = buildFullTelemetryContext();

    expect(context.utmParams).toEqual({
      utm_source: 'instagram',
      utm_medium: null,
      utm_campaign: 'spring-launch',
      utm_term: null,
      utm_content: null,
    });
  });

  it('derives device type from viewport width', () => {
    setViewportWidth(375);
    expect(buildFullTelemetryContext().deviceType).toBe('mobile');

    setViewportWidth(1280);
    expect(buildFullTelemetryContext().deviceType).toBe('desktop');
  });
});

// ---------------------------------------------------------------------------
// Submission tests (from original telemetry.test.ts)
// ---------------------------------------------------------------------------

describe('submitSearchTelemetry', () => {
  const baseConsent: ConsentPreferences = {
    version: 2,
    timestamp: new Date().toISOString(),
    essential: true,
    analytics: 'full',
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
      { ...baseConsent, analytics: 'none' },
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
      null,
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
      baseConsent,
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
      }),
    );
  });

  it('deletes analytics data using the stored anon id', async () => {
    localStorage.setItem(
      'localpulse.anon-id',
      JSON.stringify({
        id: 'a1b2c3d4-e5f6-7890-abcd-ef1234567890',
        created_at: new Date().toISOString(),
      }),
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
      }),
    );
    const overrideId = 'override-id-should-be-used';

    await deleteAnalyticsData(overrideId);

    expect(mockDeleteTelemetry).toHaveBeenCalledWith({
      anon_id: overrideId,
    });
  });
});

// ---------------------------------------------------------------------------
// Payload builder tests (merged from telemetryPayloadBuilder.test.ts)
// These use the real consent module (not mocked) so buildTelemetryPayload
// is tested with explicit consent arguments.
// ---------------------------------------------------------------------------

describe('buildTelemetryPayload', () => {
  const fullConsent: ConsentPreferences = {
    version: 2,
    timestamp: new Date().toISOString(),
    essential: true,
    analytics: 'full',
  };

  beforeEach(() => {
    localStorage.clear();

    const mockUUID = 'anon-uuid-for-payload-tests';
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

  it('returns null when baseline analytics is disabled (no consent)', () => {
    const payload = buildTelemetryPayload({
      eventName: TELEMETRY_EVENT_NAMES.SEARCH_SUBMITTED,
      consent: null,
      search: { query: 'jazz', resultsCount: 2, status: 'success' },
    });

    expect(payload).toBeNull();
  });

  it('returns null for non-baseline events when analytics level is minimal', () => {
    const minimalConsent: ConsentPreferences = {
      ...fullConsent,
      analytics: 'minimal',
    };

    const payload = buildTelemetryPayload({
      eventName: TELEMETRY_EVENT_NAMES.AUTH_COMPLETED,
      consent: minimalConsent,
      eventProperties: { provider: 'google' },
    });

    expect(payload).toBeNull();
  });

  it('builds baseline payload for minimal analytics level', () => {
    const minimalConsent: ConsentPreferences = {
      ...fullConsent,
      analytics: 'minimal',
    };

    const payload = buildTelemetryPayload({
      eventName: TELEMETRY_EVENT_NAMES.EVENT_VIEWED,
      consent: minimalConsent,
      route: '/events/abc',
      eventProperties: { poster_id: 'abc' },
    });

    expect(payload).toEqual({
      event_name: TELEMETRY_EVENT_NAMES.EVENT_VIEWED,
      route: '/events/abc',
    });
  });

  it('builds full payload with context and search properties', () => {
    const payload = buildTelemetryPayload({
      eventName: TELEMETRY_EVENT_NAMES.SEARCH_SUBMITTED,
      consent: fullConsent,
      route: '/mcp-api',
      search: { query: 'design', resultsCount: 3, status: 'success', errorMessage: null },
      eventProperties: { source: 'header' },
    });

    expect(payload).toMatchObject({
      event_name: TELEMETRY_EVENT_NAMES.SEARCH_SUBMITTED,
      route: '/mcp-api',
      query: 'design',
      results_count: 3,
      status: 'success',
      error_message: null,
      event_properties: { source: 'header' },
    });
    // Should have anon_id when full consent is given
    expect(payload?.anon_id).toBeTruthy();
  });

  it('returns null for non-baseline events when analytics is none', () => {
    const noConsent: ConsentPreferences = {
      ...fullConsent,
      analytics: 'none',
    };

    const payload = buildTelemetryPayload({
      eventName: TELEMETRY_EVENT_NAMES.UPLOAD_COMPLETED,
      consent: noConsent,
      eventProperties: { poster_id: 'abc' },
    });

    expect(payload).toBeNull();
  });
});

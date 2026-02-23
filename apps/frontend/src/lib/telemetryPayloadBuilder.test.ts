import { beforeEach, describe, expect, it, vi } from 'vitest';
import { buildTelemetryPayload, TELEMETRY_EVENT_NAMES } from './telemetryPayloadBuilder';
import type { ConsentPreferences } from './consent';

const mockGetOrCreateAnonId = vi.fn();
const mockReadConsentPreferences = vi.fn();
const mockResolveAnalyticsLevel = vi.fn();
const mockShouldTrackBaselineAnalytics = vi.fn();
const mockShouldTrackFullAnalytics = vi.fn();
const mockResolveTelemetryRoute = vi.fn();
const mockBuildFullTelemetryContext = vi.fn();

vi.mock('@/lib/consent', () => ({
  getOrCreateAnonId: (...args: unknown[]) => mockGetOrCreateAnonId(...args),
  readConsentPreferences: (...args: unknown[]) => mockReadConsentPreferences(...args),
  resolveAnalyticsLevel: (...args: unknown[]) => mockResolveAnalyticsLevel(...args),
  shouldTrackBaselineAnalytics: (...args: unknown[]) => mockShouldTrackBaselineAnalytics(...args),
  shouldTrackFullAnalytics: (...args: unknown[]) => mockShouldTrackFullAnalytics(...args),
}));

vi.mock('@/lib/telemetryContext', () => ({
  buildFullTelemetryContext: (...args: unknown[]) => mockBuildFullTelemetryContext(...args),
  resolveTelemetryRoute: (...args: unknown[]) => mockResolveTelemetryRoute(...args),
}));

describe('buildTelemetryPayload', () => {
  const fullConsent: ConsentPreferences = {
    version: 2,
    timestamp: new Date().toISOString(),
    essential: true,
    analytics: 'full',
  };

  beforeEach(() => {
    mockGetOrCreateAnonId.mockReset();
    mockReadConsentPreferences.mockReset();
    mockResolveAnalyticsLevel.mockReset();
    mockShouldTrackBaselineAnalytics.mockReset();
    mockShouldTrackFullAnalytics.mockReset();
    mockResolveTelemetryRoute.mockReset();
    mockBuildFullTelemetryContext.mockReset();

    mockReadConsentPreferences.mockReturnValue(fullConsent);
    mockShouldTrackBaselineAnalytics.mockReturnValue(true);
    mockResolveAnalyticsLevel.mockReturnValue('full');
    mockShouldTrackFullAnalytics.mockReturnValue(true);
    mockResolveTelemetryRoute.mockImplementation((routeOverride?: string | null) => routeOverride ?? '/mcp-api');
    mockGetOrCreateAnonId.mockReturnValue('anon-123');
    mockBuildFullTelemetryContext.mockReturnValue({
      timezone: 'Europe/Amsterdam',
      deviceType: 'desktop',
      browser: 'chrome',
      language: 'en-US',
      referrer: 'https://example.com',
      utmParams: {
        utm_source: 'newsletter',
        utm_medium: null,
        utm_campaign: 'spring',
        utm_term: null,
        utm_content: null,
      },
    });
  });

  it('returns null when baseline analytics is disabled', () => {
    mockShouldTrackBaselineAnalytics.mockReturnValue(false);

    const payload = buildTelemetryPayload({
      eventName: TELEMETRY_EVENT_NAMES.SEARCH_SUBMITTED,
      search: { query: 'jazz', resultsCount: 2, status: 'success' },
    });

    expect(payload).toBeNull();
  });

  it('returns null for non-baseline events when analytics level is minimal', () => {
    mockResolveAnalyticsLevel.mockReturnValue('minimal');

    const payload = buildTelemetryPayload({
      eventName: TELEMETRY_EVENT_NAMES.AUTH_COMPLETED,
      eventProperties: { provider: 'google' },
    });

    expect(payload).toBeNull();
  });

  it('builds baseline payload for minimal analytics level', () => {
    mockResolveAnalyticsLevel.mockReturnValue('minimal');
    mockShouldTrackFullAnalytics.mockReturnValue(false);

    const payload = buildTelemetryPayload({
      eventName: TELEMETRY_EVENT_NAMES.EVENT_VIEWED,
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
      search: { query: 'design', resultsCount: 3, status: 'success', errorMessage: null },
      eventProperties: { source: 'header' },
    });

    expect(payload).toEqual({
      event_name: TELEMETRY_EVENT_NAMES.SEARCH_SUBMITTED,
      route: '/mcp-api',
      anon_id: 'anon-123',
      query: 'design',
      results_count: 3,
      status: 'success',
      error_message: null,
      timezone: 'Europe/Amsterdam',
      device_type: 'desktop',
      browser: 'chrome',
      language: 'en-US',
      referrer: 'https://example.com',
      utm_source: 'newsletter',
      utm_medium: null,
      utm_campaign: 'spring',
      utm_term: null,
      utm_content: null,
      event_properties: { source: 'header' },
    });
  });

  it('returns null for non-baseline events when anon id cannot be resolved', () => {
    mockGetOrCreateAnonId.mockReturnValue(null);

    const payload = buildTelemetryPayload({
      eventName: TELEMETRY_EVENT_NAMES.UPLOAD_COMPLETED,
      eventProperties: { poster_id: 'abc' },
    });

    expect(payload).toBeNull();
  });
});

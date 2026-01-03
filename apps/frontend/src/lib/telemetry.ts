import { trackSearchTelemetry, type SearchTelemetryRequest } from '@/lib/api';
import { getAccessToken } from '@/stores/auth';
import {
  getOrCreateAnonId,
  shouldCollectLocation,
  shouldTrackAnalytics,
  type ConsentPreferences,
} from '@/lib/consent';
import { requestLocationSnapshot } from '@/lib/location';
import { MOBILE_BREAKPOINT } from '@/hooks/useMobile';

const BROWSER_MATCHERS: Array<{ label: string; matcher: RegExp }> = [
  { label: 'edge', matcher: /Edg\// },
  { label: 'chrome', matcher: /Chrome\// },
  { label: 'safari', matcher: /Safari\// },
  { label: 'firefox', matcher: /Firefox\// },
];

function getBrowserLabel(): string | null {
  if (typeof navigator === 'undefined') return null;
  const agent = navigator.userAgent || '';
  const match = BROWSER_MATCHERS.find(({ matcher }) => matcher.test(agent));
  return match ? match.label : null;
}

function getDeviceType(): string | null {
  if (typeof window === 'undefined') return null;
  return window.innerWidth < MOBILE_BREAKPOINT ? 'mobile' : 'desktop';
}

function getTimezone(): string | null {
  if (typeof Intl === 'undefined') return null;
  return Intl.DateTimeFormat().resolvedOptions().timeZone || null;
}

function getLanguage(): string | null {
  if (typeof navigator === 'undefined') return null;
  return navigator.language || null;
}

export interface SearchTelemetryInput {
  query: string;
  resultsCount: number;
  status: 'success' | 'error';
  errorMessage?: string | null;
}

export async function submitSearchTelemetry(
  input: SearchTelemetryInput,
  consent: ConsentPreferences | null
): Promise<void> {
  if (!shouldTrackAnalytics(consent)) return;

  const anonId = getOrCreateAnonId(consent);
  const location = shouldCollectLocation(consent)
    ? await requestLocationSnapshot()
    : null;

  const payload: SearchTelemetryRequest = {
    query: input.query,
    results_count: input.resultsCount,
    status: input.status,
    error_message: input.errorMessage ?? null,
    anon_id: anonId,
    timezone: getTimezone(),
    device_type: getDeviceType(),
    browser: getBrowserLabel(),
    language: getLanguage(),
    location: location
      ? {
        latitude: location.latitude,
        longitude: location.longitude,
        accuracy: location.accuracy,
      }
      : null,
  };

  const token = getAccessToken();

  try {
    await trackSearchTelemetry(payload, token ?? undefined);
  } catch {
    // Telemetry failures should never block the primary search flow.
  }
}

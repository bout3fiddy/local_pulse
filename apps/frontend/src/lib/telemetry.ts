import { deleteTelemetry, trackProductTelemetry, type ProductTelemetryRequest } from '@/lib/api';
import {
  getOrCreateAnonId,
  getStoredAnonId,
  readConsentPreferences,
  resolveAnalyticsLevel,
  shouldCollectLocation,
  shouldTrackBaselineAnalytics,
  shouldTrackFullAnalytics,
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
const DEFAULT_ROUTE = '/';
const TELEMETRY_EVENT_NAMES = {
  SEARCH_SUBMITTED: 'search_submitted',
  EVENT_VIEWED: 'event_viewed',
  EVENT_LIKED: 'event_liked',
  UPLOAD_STARTED: 'upload_started',
  UPLOAD_COMPLETED: 'upload_completed',
  AUTH_STARTED: 'auth_started',
  AUTH_COMPLETED: 'auth_completed',
} as const;
const BASELINE_EVENT_NAMES = new Set<TelemetryEventName>([
  TELEMETRY_EVENT_NAMES.SEARCH_SUBMITTED,
  TELEMETRY_EVENT_NAMES.EVENT_VIEWED,
]);
const LOCATION_EVENT_NAMES = new Set<TelemetryEventName>([
  TELEMETRY_EVENT_NAMES.SEARCH_SUBMITTED,
]);
const UTM_KEYS = [
  'utm_source',
  'utm_medium',
  'utm_campaign',
  'utm_term',
  'utm_content',
] as const;

export type TelemetryEventName = typeof TELEMETRY_EVENT_NAMES[keyof typeof TELEMETRY_EVENT_NAMES];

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

function getRoute(): string | null {
  if (typeof window === 'undefined') return null;
  const path = window.location.pathname || '';
  const hash = window.location.hash || '';
  return (path + hash) || DEFAULT_ROUTE;
}

function getReferrer(): string | null {
  if (typeof document === 'undefined') return null;
  return document.referrer || null;
}

function getUtmParams(): Partial<Record<typeof UTM_KEYS[number], string>> {
  if (typeof window === 'undefined') return {};
  const params = new URLSearchParams(window.location.search);
  const utm: Partial<Record<typeof UTM_KEYS[number], string>> = {};

  for (const key of UTM_KEYS) {
    const value = params.get(key);
    if (value) {
      utm[key] = value;
    }
  }

  return utm;
}

export interface SearchTelemetryInput {
  query: string;
  resultsCount: number;
  status: 'success' | 'error';
  errorMessage?: string | null;
}

export interface TelemetryEventInput {
  eventName: TelemetryEventName;
  consent?: ConsentPreferences | null;
  route?: string | null;
  search?: SearchTelemetryInput;
  eventProperties?: Record<string, unknown> | null;
  allowLocation?: boolean;
}

export async function submitTelemetryEvent(input: TelemetryEventInput): Promise<void> {
  const consent = input.consent === undefined ? readConsentPreferences() : input.consent;
  if (!shouldTrackBaselineAnalytics(consent)) return;

  const analyticsLevel = resolveAnalyticsLevel(consent);
  const eventName = input.eventName;
  const isBaselineEvent = BASELINE_EVENT_NAMES.has(eventName);
  const route = input.route ?? getRoute();
  const allowLocation = input.allowLocation ?? false;

  if (!route) return;
  if (analyticsLevel === 'minimal' && !isBaselineEvent) return;

  const payload: ProductTelemetryRequest = {
    event_name: eventName,
    route,
  };

  if (shouldTrackFullAnalytics(consent)) {
    const anonId = getOrCreateAnonId(consent);
    if (!anonId) {
      if (!isBaselineEvent) return;
    } else {
      payload.anon_id = anonId;
      payload.timezone = getTimezone();
      payload.device_type = getDeviceType();
      payload.browser = getBrowserLabel();
      payload.language = getLanguage();
      payload.referrer = getReferrer();
      payload.event_properties = input.eventProperties ?? null;

      const utmParams = getUtmParams();
      payload.utm_source = utmParams.utm_source ?? null;
      payload.utm_medium = utmParams.utm_medium ?? null;
      payload.utm_campaign = utmParams.utm_campaign ?? null;
      payload.utm_term = utmParams.utm_term ?? null;
      payload.utm_content = utmParams.utm_content ?? null;

      if (input.search) {
        payload.query = input.search.query;
        payload.results_count = input.search.resultsCount;
        payload.status = input.search.status;
        payload.error_message = input.search.errorMessage ?? null;
      }

      if (allowLocation && shouldCollectLocation(consent) && LOCATION_EVENT_NAMES.has(eventName)) {
        const location = await requestLocationSnapshot();
        payload.location = location
          ? {
            latitude: location.latitude,
            longitude: location.longitude,
            accuracy: location.accuracy,
          }
          : null;
      }
    }
  }

  try {
    await trackProductTelemetry(payload);
  } catch {
    // Telemetry failures should never block the primary user flow.
  }
}

export async function submitSearchTelemetry(
  input: SearchTelemetryInput,
  consent: ConsentPreferences | null,
  allowLocation: boolean = false
): Promise<void> {
  await submitTelemetryEvent({
    eventName: TELEMETRY_EVENT_NAMES.SEARCH_SUBMITTED,
    consent,
    search: input,
    allowLocation,
  });
}

export async function submitEventViewTelemetry(
  eventId: string,
  consent?: ConsentPreferences | null
): Promise<void> {
  await submitTelemetryEvent({
    eventName: TELEMETRY_EVENT_NAMES.EVENT_VIEWED,
    consent,
    eventProperties: { poster_id: eventId },
  });
}

export async function submitLikeTelemetry(
  eventId: string,
  consent?: ConsentPreferences | null
): Promise<void> {
  await submitTelemetryEvent({
    eventName: TELEMETRY_EVENT_NAMES.EVENT_LIKED,
    consent,
    eventProperties: { poster_id: eventId },
  });
}

export async function submitUploadStartedTelemetry(
  source: string,
  consent?: ConsentPreferences | null
): Promise<void> {
  await submitTelemetryEvent({
    eventName: TELEMETRY_EVENT_NAMES.UPLOAD_STARTED,
    consent,
    eventProperties: { source },
  });
}

export async function submitUploadCompletedTelemetry(
  eventId: string | null,
  consent?: ConsentPreferences | null
): Promise<void> {
  await submitTelemetryEvent({
    eventName: TELEMETRY_EVENT_NAMES.UPLOAD_COMPLETED,
    consent,
    eventProperties: eventId ? { poster_id: eventId } : null,
  });
}

export async function submitAuthStartedTelemetry(
  provider: string,
  consent?: ConsentPreferences | null
): Promise<void> {
  await submitTelemetryEvent({
    eventName: TELEMETRY_EVENT_NAMES.AUTH_STARTED,
    consent,
    eventProperties: { provider },
  });
}

export async function submitAuthCompletedTelemetry(
  provider: string | null,
  consent?: ConsentPreferences | null
): Promise<void> {
  await submitTelemetryEvent({
    eventName: TELEMETRY_EVENT_NAMES.AUTH_COMPLETED,
    consent,
    eventProperties: provider ? { provider } : null,
  });
}

export async function deleteAnalyticsData(anonIdOverride?: string): Promise<void> {
  const anonId = anonIdOverride ?? getStoredAnonId();
  if (!anonId) return;

  await deleteTelemetry({ anon_id: anonId });
}

export { TELEMETRY_EVENT_NAMES };

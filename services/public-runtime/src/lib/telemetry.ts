import { deleteTelemetry, trackProductTelemetry, type ProductTelemetryRequest } from '@/lib/api';
import {
  getOrCreateAnonId,
  getStoredAnonId,
  readConsentPreferences,
  resolveAnalyticsLevel,
  shouldTrackBaselineAnalytics,
  shouldTrackFullAnalytics,
  type ConsentPreferences,
} from '@/lib/consent';
import { MOBILE_BREAKPOINT } from '@/hooks/useMobile';

// ---------------------------------------------------------------------------
// Telemetry context helpers (merged from telemetryContext.ts)
// ---------------------------------------------------------------------------

const BROWSER_MATCHERS: Array<{ label: string; matcher: RegExp }> = [
  { label: 'edge', matcher: /Edg\// },
  { label: 'chrome', matcher: /Chrome\// },
  { label: 'safari', matcher: /Safari\// },
  { label: 'firefox', matcher: /Firefox\// },
];

const DEFAULT_ROUTE = '/';
const UTM_KEYS = [
  'utm_source',
  'utm_medium',
  'utm_campaign',
  'utm_term',
  'utm_content',
] as const;

type UtmParams = Record<(typeof UTM_KEYS)[number], string | null>;

const EMPTY_UTM_PARAMS: UtmParams = {
  utm_source: null,
  utm_medium: null,
  utm_campaign: null,
  utm_term: null,
  utm_content: null,
};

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
  return path + hash || DEFAULT_ROUTE;
}

function getReferrer(): string | null {
  if (typeof document === 'undefined') return null;
  return document.referrer || null;
}

function getUtmParams(): UtmParams {
  if (typeof window === 'undefined') return { ...EMPTY_UTM_PARAMS };
  const params = new URLSearchParams(window.location.search);
  const utm: UtmParams = { ...EMPTY_UTM_PARAMS };

  for (const key of UTM_KEYS) {
    utm[key] = params.get(key);
  }

  return utm;
}

export interface FullTelemetryContext {
  timezone: string | null;
  deviceType: string | null;
  browser: string | null;
  language: string | null;
  referrer: string | null;
  utmParams: UtmParams;
}

export function resolveTelemetryRoute(routeOverride?: string | null): string | null {
  return routeOverride ?? getRoute();
}

export function buildFullTelemetryContext(): FullTelemetryContext {
  return {
    timezone: getTimezone(),
    deviceType: getDeviceType(),
    browser: getBrowserLabel(),
    language: getLanguage(),
    referrer: getReferrer(),
    utmParams: getUtmParams(),
  };
}

// ---------------------------------------------------------------------------
// Event names & types (merged from telemetryPayloadBuilder.ts)
// ---------------------------------------------------------------------------

export const TELEMETRY_EVENT_NAMES = {
  SEARCH_SUBMITTED: 'search_submitted',
  SEARCH_RESULT_CLICKED: 'search_result_clicked',
  EVENT_VIEWED: 'event_viewed',
  EVENT_LIKED: 'event_liked',
  EVENT_DWELL: 'event_dwell',
  FILTER_APPLIED: 'filter_applied',
  SHARE_CLICKED: 'share_clicked',
  COPY_LINK: 'copy_link',
  UPLOAD_STARTED: 'upload_started',
  UPLOAD_COMPLETED: 'upload_completed',
  AUTH_STARTED: 'auth_started',
  AUTH_COMPLETED: 'auth_completed',
  OPENROUTER_CALL_COMPLETED: 'openrouter_call_completed',
} as const;

export type TelemetryEventName = (typeof TELEMETRY_EVENT_NAMES)[keyof typeof TELEMETRY_EVENT_NAMES];

const BASELINE_EVENT_NAMES = new Set<TelemetryEventName>([
  TELEMETRY_EVENT_NAMES.SEARCH_SUBMITTED,
  TELEMETRY_EVENT_NAMES.EVENT_VIEWED,
]);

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
}

// ---------------------------------------------------------------------------
// Payload builder (merged from telemetryPayloadBuilder.ts)
// ---------------------------------------------------------------------------

export const buildTelemetryPayload = (
  input: TelemetryEventInput,
): ProductTelemetryRequest | null => {
  const consent = input.consent === undefined ? readConsentPreferences() : input.consent;
  if (!shouldTrackBaselineAnalytics(consent)) return null;

  const analyticsLevel = resolveAnalyticsLevel(consent);
  const isBaselineEvent = BASELINE_EVENT_NAMES.has(input.eventName);
  const route = resolveTelemetryRoute(input.route);

  if (!route) return null;
  if (analyticsLevel === 'minimal' && !isBaselineEvent) return null;

  const payload: ProductTelemetryRequest = {
    event_name: input.eventName,
    route,
  };

  if (!shouldTrackFullAnalytics(consent)) {
    return payload;
  }

  const anonId = getOrCreateAnonId(consent);
  if (!anonId) {
    return isBaselineEvent ? payload : null;
  }

  const fullContext = buildFullTelemetryContext();

  payload.anon_id = anonId;
  payload.timezone = fullContext.timezone;
  payload.device_type = fullContext.deviceType;
  payload.browser = fullContext.browser;
  payload.language = fullContext.language;
  payload.referrer = fullContext.referrer;
  payload.event_properties = input.eventProperties ?? null;

  Object.assign(payload, fullContext.utmParams);

  if (input.search) {
    payload.query = input.search.query;
    payload.results_count = input.search.resultsCount;
    payload.status = input.search.status;
    payload.error_message = input.search.errorMessage ?? null;
  }

  return payload;
};

// ---------------------------------------------------------------------------
// Event submission (public API)
// ---------------------------------------------------------------------------

export async function submitTelemetryEvent(input: TelemetryEventInput): Promise<void> {
  const payload = buildTelemetryPayload(input);
  if (!payload) return;

  try {
    await trackProductTelemetry(payload);
  } catch {
    // Telemetry failures should never block the primary user flow.
  }
}

export async function submitSearchTelemetry(
  input: SearchTelemetryInput,
  consent: ConsentPreferences | null,
): Promise<void> {
  await submitTelemetryEvent({
    eventName: TELEMETRY_EVENT_NAMES.SEARCH_SUBMITTED,
    consent,
    search: input,
  });
}

export async function submitEventViewTelemetry(
  eventId: string,
  consent?: ConsentPreferences | null,
): Promise<void> {
  await submitTelemetryEvent({
    eventName: TELEMETRY_EVENT_NAMES.EVENT_VIEWED,
    consent,
    eventProperties: { poster_id: eventId },
  });
}

export async function submitLikeTelemetry(
  eventId: string,
  consent?: ConsentPreferences | null,
): Promise<void> {
  await submitTelemetryEvent({
    eventName: TELEMETRY_EVENT_NAMES.EVENT_LIKED,
    consent,
    eventProperties: { poster_id: eventId },
  });
}

export async function submitUploadStartedTelemetry(
  source: string,
  consent?: ConsentPreferences | null,
): Promise<void> {
  await submitTelemetryEvent({
    eventName: TELEMETRY_EVENT_NAMES.UPLOAD_STARTED,
    consent,
    eventProperties: { source },
  });
}

export async function submitUploadCompletedTelemetry(
  eventId: string | null,
  consent?: ConsentPreferences | null,
): Promise<void> {
  await submitTelemetryEvent({
    eventName: TELEMETRY_EVENT_NAMES.UPLOAD_COMPLETED,
    consent,
    eventProperties: eventId ? { poster_id: eventId } : null,
  });
}

export async function submitAuthStartedTelemetry(
  provider: string,
  consent?: ConsentPreferences | null,
): Promise<void> {
  await submitTelemetryEvent({
    eventName: TELEMETRY_EVENT_NAMES.AUTH_STARTED,
    consent,
    eventProperties: { provider },
  });
}

export async function submitAuthCompletedTelemetry(
  provider: string | null,
  consent?: ConsentPreferences | null,
): Promise<void> {
  await submitTelemetryEvent({
    eventName: TELEMETRY_EVENT_NAMES.AUTH_COMPLETED,
    consent,
    eventProperties: provider ? { provider } : null,
  });
}

export async function submitSearchResultClickedTelemetry(
  input: {
    query: string;
    posterId: string;
    position: number;
    resultsCount: number;
    source?: string;
  },
  consent?: ConsentPreferences | null,
): Promise<void> {
  await submitTelemetryEvent({
    eventName: TELEMETRY_EVENT_NAMES.SEARCH_RESULT_CLICKED,
    consent,
    eventProperties: {
      query: input.query,
      poster_id: input.posterId,
      position: input.position,
      results_count: input.resultsCount,
      source: input.source ?? 'search',
    },
  });
}

export async function submitFilterAppliedTelemetry(
  input: {
    filter: string;
    source?: string;
  },
  consent?: ConsentPreferences | null,
): Promise<void> {
  await submitTelemetryEvent({
    eventName: TELEMETRY_EVENT_NAMES.FILTER_APPLIED,
    consent,
    eventProperties: {
      filter: input.filter,
      source: input.source ?? 'browse',
    },
  });
}

export async function submitEventDwellTelemetry(
  posterId: string,
  dwellMs: number,
  consent?: ConsentPreferences | null,
): Promise<void> {
  await submitTelemetryEvent({
    eventName: TELEMETRY_EVENT_NAMES.EVENT_DWELL,
    consent,
    eventProperties: {
      poster_id: posterId,
      dwell_ms: Math.max(0, Math.round(dwellMs)),
    },
  });
}

export async function submitShareClickedTelemetry(
  posterId: string,
  channel: string,
  consent?: ConsentPreferences | null,
): Promise<void> {
  await submitTelemetryEvent({
    eventName: TELEMETRY_EVENT_NAMES.SHARE_CLICKED,
    consent,
    eventProperties: {
      poster_id: posterId,
      channel,
    },
  });
}

export async function submitCopyLinkTelemetry(
  posterId: string,
  consent?: ConsentPreferences | null,
): Promise<void> {
  await submitTelemetryEvent({
    eventName: TELEMETRY_EVENT_NAMES.COPY_LINK,
    consent,
    eventProperties: {
      poster_id: posterId,
    },
  });
}

export async function deleteAnalyticsData(anonIdOverride?: string): Promise<void> {
  const anonId = anonIdOverride ?? getStoredAnonId();
  if (!anonId) return;

  await deleteTelemetry({ anon_id: anonId });
}

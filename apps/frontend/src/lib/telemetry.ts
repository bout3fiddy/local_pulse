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
import { buildFullTelemetryContext, resolveTelemetryRoute } from '@/lib/telemetryContext';

const TELEMETRY_EVENT_NAMES = {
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
const BASELINE_EVENT_NAMES = new Set<TelemetryEventName>([
  TELEMETRY_EVENT_NAMES.SEARCH_SUBMITTED,
  TELEMETRY_EVENT_NAMES.EVENT_VIEWED,
]);

export type TelemetryEventName = typeof TELEMETRY_EVENT_NAMES[keyof typeof TELEMETRY_EVENT_NAMES];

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

export async function submitTelemetryEvent(input: TelemetryEventInput): Promise<void> {
  const consent = input.consent === undefined ? readConsentPreferences() : input.consent;
  if (!shouldTrackBaselineAnalytics(consent)) return;

  const analyticsLevel = resolveAnalyticsLevel(consent);
  const eventName = input.eventName;
  const isBaselineEvent = BASELINE_EVENT_NAMES.has(eventName);
  const route = resolveTelemetryRoute(input.route);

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
  consent: ConsentPreferences | null
): Promise<void> {
  await submitTelemetryEvent({
    eventName: TELEMETRY_EVENT_NAMES.SEARCH_SUBMITTED,
    consent,
    search: input,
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

export async function submitSearchResultClickedTelemetry(
  input: {
    query: string;
    posterId: string;
    position: number;
    resultsCount: number;
    source?: string;
  },
  consent?: ConsentPreferences | null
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
  consent?: ConsentPreferences | null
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
  consent?: ConsentPreferences | null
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
  consent?: ConsentPreferences | null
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
  consent?: ConsentPreferences | null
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

export { TELEMETRY_EVENT_NAMES };

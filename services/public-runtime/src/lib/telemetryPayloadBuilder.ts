import type { ProductTelemetryRequest } from '@/lib/api';
import {
  getOrCreateAnonId,
  readConsentPreferences,
  resolveAnalyticsLevel,
  shouldTrackBaselineAnalytics,
  shouldTrackFullAnalytics,
  type ConsentPreferences,
} from '@/lib/consent';
import { buildFullTelemetryContext, resolveTelemetryRoute } from '@/lib/telemetryContext';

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

export type TelemetryEventName = typeof TELEMETRY_EVENT_NAMES[keyof typeof TELEMETRY_EVENT_NAMES];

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

export const buildTelemetryPayload = (
  input: TelemetryEventInput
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

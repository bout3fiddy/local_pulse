import { deleteTelemetry, trackProductTelemetry } from '@/lib/api';
import { getStoredAnonId, type ConsentPreferences } from '@/lib/consent';
import {
  buildTelemetryPayload,
  TELEMETRY_EVENT_NAMES,
  type SearchTelemetryInput,
  type TelemetryEventInput,
  type TelemetryEventName,
} from '@/lib/telemetryPayloadBuilder';

export type { SearchTelemetryInput, TelemetryEventInput, TelemetryEventName };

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

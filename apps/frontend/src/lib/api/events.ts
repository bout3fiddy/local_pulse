import type { EventsResponse, EventsQuery, EventDetail } from '@/types/event';
import { api } from './client';
import {
  authHeadersFromOptionalToken,
  optionalAuthHeadersFromToken,
  requireAuthHeadersFromToken,
} from './session';
import { objectToQueryString, type ParamRecord } from '@/utils/url';

export async function fetchEvents(query: EventsQuery = {}): Promise<EventsResponse> {
  const queryString = objectToQueryString(query as unknown as ParamRecord);
  return api.get<EventsResponse>(`/events${queryString}`);
}

export interface SearchEventsRequest {
  query: string;
  limit?: number;
  time_intent?: 'today' | 'weekend';
  city?: string;
  timezone?: string;
}

export async function searchEvents(request: SearchEventsRequest): Promise<EventsResponse> {
  return api.post<EventsResponse>('/events/search', request);
}

export interface ProductTelemetryRequest {
  event_name: string;
  route: string;
  anon_id?: string | null;
  query?: string | null;
  results_count?: number | null;
  status?: 'success' | 'error' | null;
  error_message?: string | null;
  timezone?: string | null;
  device_type?: string | null;
  browser?: string | null;
  language?: string | null;
  referrer?: string | null;
  utm_source?: string | null;
  utm_medium?: string | null;
  utm_campaign?: string | null;
  utm_term?: string | null;
  utm_content?: string | null;
  event_properties?: Record<string, unknown> | null;
}

export async function trackProductTelemetry(
  request: ProductTelemetryRequest,
  token?: string
): Promise<void> {
  const headers = authHeadersFromOptionalToken(token);
  await api.post<void>('/events/telemetry', request, { headers });
}

export interface DeleteTelemetryRequest {
  anon_id: string;
}

export async function deleteTelemetry(
  request: DeleteTelemetryRequest,
  token?: string
): Promise<void> {
  const headers = authHeadersFromOptionalToken(token);
  await api.post<void>('/events/telemetry/delete', request, { headers });
}

export async function fetchEventDetail(
  posterId: string,
  token?: string,
  options?: { cache?: RequestCache }
): Promise<EventDetail | null> {
  const headers = optionalAuthHeadersFromToken(token);
  const requestOptions: { headers?: Record<string, string>; cache?: RequestCache } = { headers };
  if (options?.cache) {
    requestOptions.cache = options.cache;
  }
  return api.get<EventDetail>(`/events/${posterId}`, requestOptions);
}

export type BatchEventDetailResponse = Record<string, EventDetail>;

export async function fetchEventDetailsBatch(
  posterIds: string[]
): Promise<BatchEventDetailResponse> {
  return api.post<BatchEventDetailResponse>('/events/batch', {
    poster_ids: posterIds,
  });
}

export interface CanEditResponse {
  can_edit: boolean;
  reason: string;
}

export interface SavePulseScriptResponse {
  status: 'success' | 'error';
  poster_id: string;
}

export async function checkCanEdit(posterId: string, token: string): Promise<CanEditResponse> {
  return api.get<CanEditResponse>(`/poster/${posterId}/can-edit`, {
    headers: requireAuthHeadersFromToken(token),
  });
}

export interface PosterStatus {
  poster_id: string;
  status: string;
  is_ready: boolean;
  is_processing: boolean;
  is_rejected: boolean;
  rejection_reason: string | null;
  is_failed: boolean;
  failed_reason: string | null;
  title: string | null;
}

export async function fetchPosterStatus(posterId: string, token: string): Promise<PosterStatus> {
  return api.get<PosterStatus>(`/poster/${posterId}/status`, {
    headers: requireAuthHeadersFromToken(token),
  });
}

export async function savePulseScript(
  posterId: string,
  content: string,
  token: string
): Promise<SavePulseScriptResponse> {
  return api.put<SavePulseScriptResponse>(
    `/events/${posterId}/pulse-script`,
    { compiled_pulse_script: content },
    {
      headers: requireAuthHeadersFromToken(token),
      timeout: 60000,
    }
  );
}

export interface UserPoster {
  poster_id: string;
  poster_url: string;
  title: string | null;
  venue_name: string | null;
  venue_city: string | null;
  event_date: string | null;
  status: string;
  published?: boolean;
  created_at: string;
}

export async function fetchUserPosters(token: string): Promise<UserPoster[]> {
  return api.get<UserPoster[]>('/my-posters', {
    headers: requireAuthHeadersFromToken(token),
  });
}

export interface DeletePosterResponse {
  status: 'success';
  poster_id: string;
}

export async function deleteUserPoster(
  posterId: string,
  token: string
): Promise<DeletePosterResponse> {
  return api.delete<DeletePosterResponse>(`/poster/${posterId}`, {
    headers: requireAuthHeadersFromToken(token),
  });
}

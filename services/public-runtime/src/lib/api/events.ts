import type { EventsResponse, EventsQuery, EventDetail } from '@/types/event';
import { api } from './client';
import {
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

export async function fetchEventDetailBySlug(
  eventSlug: string,
  options?: {
    citySlug?: string | null;
    token?: string;
    cache?: RequestCache;
  }
): Promise<EventDetail | null> {
  const headers = optionalAuthHeadersFromToken(options?.token);
  const requestOptions: { headers?: Record<string, string>; cache?: RequestCache } = { headers };
  if (options?.cache) {
    requestOptions.cache = options.cache;
  }

  const citySlug = options?.citySlug?.trim();
  const queryString = citySlug
    ? `?city_slug=${encodeURIComponent(citySlug)}`
    : '';

  return api.get<EventDetail>(
    `/events/by-slug/${encodeURIComponent(eventSlug)}${queryString}`,
    requestOptions
  );
}

export type BatchEventDetailResponse = Record<string, EventDetail>;

export async function fetchEventDetailsBatch(
  posterIds: string[]
): Promise<BatchEventDetailResponse> {
  return api.post<BatchEventDetailResponse>('/events/batch', {
    poster_ids: posterIds,
  });
}

/** Structured partial update for a published event. */
export interface EventPatchPayload {
  title?: string;
  description?: string;
  event_datetime?: string | null;
  location?: string;
  ticketing_url?: string;
  pricing?: Record<string, unknown>;
  is_cancelled?: boolean;
  is_sold_out?: boolean;
  is_postponed?: boolean;
  atmosphere_tags?: string[];
  overall_theme?: string;
  venue_city?: string;
}

/**
 * Apply a structured patch to a published event.
 * Returns the refreshed EventDetail after mutation.
 */
export async function patchEventDetail(
  posterId: string,
  patch: EventPatchPayload,
  token: string
): Promise<EventDetail> {
  return api.patch<EventDetail>(`/events/${posterId}`, patch, {
    headers: requireAuthHeadersFromToken(token),
    timeout: 30000,
  });
}

// ---- Published-poster media mutations ----

export interface PosterMediaResponse {
  id: string;
  poster_id: string;
  media_type: 'image' | 'video';
  sort_order: number;
  is_primary: boolean;
  width: number | null;
  height: number | null;
  duration_seconds: number | null;
  media_url: string | null;
  preview_url: string | null;
}

export async function uploadPosterMedia(
  posterId: string,
  file: File,
  options: { media_type: 'image' | 'video'; sort_order: number; is_primary: boolean },
  token: string
): Promise<PosterMediaResponse> {
  const contentType = file.type || 'application/octet-stream';
  const safeFile = new File([file], file.name.replace(/[^a-zA-Z0-9._-]/g, '_'), {
    type: contentType,
  });

  const formData = new FormData();
  formData.append('file', safeFile);
  formData.append('media_type', options.media_type);
  formData.append('sort_order', String(options.sort_order));
  formData.append('is_primary', options.is_primary ? 'true' : 'false');

  return api.upload<PosterMediaResponse>(`/poster/${posterId}/media`, formData, {
    headers: requireAuthHeadersFromToken(token),
    timeout: 60000,
  });
}

export async function replacePosterMedia(
  posterId: string,
  mediaId: string,
  file: File,
  options: { media_type: 'image' | 'video'; sort_order: number; is_primary: boolean },
  token: string
): Promise<PosterMediaResponse> {
  const contentType = file.type || 'application/octet-stream';
  const safeFile = new File([file], file.name.replace(/[^a-zA-Z0-9._-]/g, '_'), {
    type: contentType,
  });

  const formData = new FormData();
  formData.append('file', safeFile);
  formData.append('media_type', options.media_type);
  formData.append('sort_order', String(options.sort_order));
  formData.append('is_primary', options.is_primary ? 'true' : 'false');

  return api.upload<PosterMediaResponse>(`/poster/${posterId}/media/${mediaId}/replace`, formData, {
    headers: requireAuthHeadersFromToken(token),
    timeout: 60000,
  });
}

export interface MediaSyncItem {
  id: string;
  sort_order: number;
  is_primary: boolean;
}

export async function syncPosterMedia(
  posterId: string,
  media: MediaSyncItem[],
  token: string
): Promise<void> {
  await api.put(`/poster/${posterId}/media`, { media }, {
    headers: requireAuthHeadersFromToken(token),
  });
}

export async function deletePosterMedia(
  posterId: string,
  mediaId: string,
  token: string
): Promise<void> {
  await api.delete(`/poster/${posterId}/media/${mediaId}`, {
    headers: requireAuthHeadersFromToken(token),
  });
}

export async function patchEntityDescription(
  posterId: string,
  entityName: string,
  description: string,
  token: string
): Promise<void> {
  await api.patch(`/poster/${posterId}/entity-description`, { entity_name: entityName, description }, {
    headers: requireAuthHeadersFromToken(token),
  });
}

/** Unified entity patch by ID: description, event_role, social_media. */
export interface EntityPatchPayload {
  description?: string;
  event_role?: string;
  social_media?: Record<string, string>;
}

export async function patchEntity(
  posterId: string,
  entityId: string | number,
  patch: EntityPatchPayload,
  token: string
): Promise<void> {
  await api.patch(`/poster/${posterId}/entity/${entityId}`, patch, {
    headers: requireAuthHeadersFromToken(token),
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

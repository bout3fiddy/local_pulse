import type {
  CanEditResponse,
  CityCountsResponse,
  EntityPatch,
  EventDetail,
  EventPatch,
  EventsQuery,
  EventsResponse,
  MediaSyncItem,
  PosterMedia,
  PosterStatus,
  SearchEventsRequest,
  UserPoster,
} from "@localpulse/api-contracts";
import { api } from "./client";
import { sanitizeFilename } from "./draftNormalization";
import {
  optionalAuthHeadersFromToken,
  requireAuthHeadersFromToken,
} from "./session";
import { API_DEFAULT_TIMEOUT_MS, API_UPLOAD_TIMEOUT_MS } from "./timeouts";
import { objectToQueryString, type ParamRecord } from "@/utils/url";

export type {
  CanEditResponse,
  PosterStatus,
  SearchEventsRequest,
  UserPoster,
} from "@localpulse/api-contracts";
export type EventPatchPayload = EventPatch;
export type PosterMediaResponse = PosterMedia;
export type EntityPatchPayload = EntityPatch;
export type { MediaSyncItem };

export async function fetchEvents(
  query: EventsQuery = {},
): Promise<EventsResponse> {
  const queryString = objectToQueryString(query as unknown as ParamRecord);
  return api.get<EventsResponse>(`/events${queryString}`);
}

/**
 * Past-only feed for the landing's Past tab. The default landing
 * `/api/events` excludes past rows so the chip count and grid agree
 * — past events live behind their own endpoint and are loaded on
 * demand when the user opens the Past tab.
 */
export async function fetchPastEvents(
  query: EventsQuery = {},
): Promise<EventsResponse> {
  const queryString = objectToQueryString(query as unknown as ParamRecord);
  return api.get<EventsResponse>(`/events/past${queryString}`);
}

export async function searchEvents(
  request: SearchEventsRequest,
): Promise<EventsResponse> {
  return api.post<EventsResponse>("/events/search", request);
}

/**
 * Authoritative per-city totals for the landing city-selector chips.
 * Prefer this over aggregating counts from the paginated list payload.
 */
export async function fetchCityCounts(): Promise<CityCountsResponse> {
  return api.get<CityCountsResponse>("/events/city-counts");
}

export async function fetchEventDetail(
  posterId: string,
  token?: string,
  options?: { cache?: RequestCache },
): Promise<EventDetail | null> {
  const headers = optionalAuthHeadersFromToken(token);
  const requestOptions: {
    headers?: Record<string, string>;
    cache?: RequestCache;
  } = { headers };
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
  },
): Promise<EventDetail | null> {
  const headers = optionalAuthHeadersFromToken(options?.token);
  const requestOptions: {
    headers?: Record<string, string>;
    cache?: RequestCache;
  } = { headers };
  if (options?.cache) {
    requestOptions.cache = options.cache;
  }

  const citySlug = options?.citySlug?.trim();
  const queryString = citySlug
    ? `?city_slug=${encodeURIComponent(citySlug)}`
    : "";

  return api.get<EventDetail>(
    `/events/by-slug/${encodeURIComponent(eventSlug)}${queryString}`,
    requestOptions,
  );
}

export type BatchEventDetailResponse = Record<string, EventDetail>;

export async function fetchEventDetailsBatch(
  posterIds: string[],
): Promise<BatchEventDetailResponse> {
  return api.post<BatchEventDetailResponse>("/events/batch", {
    poster_ids: posterIds,
  });
}

/**
 * Apply a structured patch to a published event.
 * Returns the refreshed EventDetail after mutation.
 */
export async function patchEventDetail(
  posterId: string,
  patch: EventPatchPayload,
  token: string,
): Promise<EventDetail> {
  return api.patch<EventDetail>(`/events/${posterId}`, patch, {
    headers: requireAuthHeadersFromToken(token),
    timeout: API_DEFAULT_TIMEOUT_MS,
  });
}

// ---- Published-poster media mutations ----

function buildMediaFormData(
  file: File,
  options: {
    media_type: "image" | "video";
    sort_order: number;
    is_primary: boolean;
  },
): FormData {
  const safeFile = new File([file], sanitizeFilename(file.name), {
    type: file.type || "application/octet-stream",
  });
  const formData = new FormData();
  formData.append("file", safeFile);
  formData.append("media_type", options.media_type);
  formData.append("sort_order", String(options.sort_order));
  formData.append("is_primary", options.is_primary ? "true" : "false");
  return formData;
}

export async function uploadPosterMedia(
  posterId: string,
  file: File,
  options: {
    media_type: "image" | "video";
    sort_order: number;
    is_primary: boolean;
  },
  token: string,
): Promise<PosterMediaResponse> {
  return api.upload<PosterMediaResponse>(
    `/poster/${posterId}/media`,
    buildMediaFormData(file, options),
    {
      headers: requireAuthHeadersFromToken(token),
      timeout: API_UPLOAD_TIMEOUT_MS,
    },
  );
}

export async function replacePosterMedia(
  posterId: string,
  mediaId: string,
  file: File,
  options: {
    media_type: "image" | "video";
    sort_order: number;
    is_primary: boolean;
  },
  token: string,
): Promise<PosterMediaResponse> {
  return api.upload<PosterMediaResponse>(
    `/poster/${posterId}/media/${mediaId}/replace`,
    buildMediaFormData(file, options),
    {
      headers: requireAuthHeadersFromToken(token),
      timeout: API_UPLOAD_TIMEOUT_MS,
    },
  );
}

export async function syncPosterMedia(
  posterId: string,
  media: MediaSyncItem[],
  token: string,
): Promise<void> {
  await api.put(
    `/poster/${posterId}/media`,
    { media },
    {
      headers: requireAuthHeadersFromToken(token),
    },
  );
}

export async function deletePosterMedia(
  posterId: string,
  mediaId: string,
  token: string,
): Promise<void> {
  await api.delete(`/poster/${posterId}/media/${mediaId}`, {
    headers: requireAuthHeadersFromToken(token),
  });
}

// ---- Entity CRUD ----

import type { EventEntityDraft } from "@localpulse/api-contracts";

export type AddEntityPayload = EventEntityDraft;

export async function addEntity(
  posterId: string,
  payload: AddEntityPayload,
  token: string,
): Promise<{ status: string; entity_id: number | null }> {
  return api.post(`/events/${posterId}/entities`, payload, {
    headers: requireAuthHeadersFromToken(token),
  });
}

export async function patchEntity(
  posterId: string,
  entityId: string | number,
  patch: EntityPatchPayload,
  token: string,
): Promise<void> {
  await api.patch(`/events/${posterId}/entities/${entityId}`, patch, {
    headers: requireAuthHeadersFromToken(token),
  });
}

export async function removeEntity(
  posterId: string,
  entityId: string | number,
  token: string,
): Promise<{ status: string }> {
  return api.delete<{ status: string }>(
    `/events/${posterId}/entities/${entityId}`,
    {
      headers: requireAuthHeadersFromToken(token),
    },
  );
}

export async function checkCanEdit(
  posterId: string,
  token: string,
): Promise<CanEditResponse> {
  return api.get<CanEditResponse>(`/poster/${posterId}/can-edit`, {
    headers: requireAuthHeadersFromToken(token),
  });
}


export async function fetchUserPosters(token: string): Promise<UserPoster[]> {
  return api.get<UserPoster[]>("/my-posters", {
    headers: requireAuthHeadersFromToken(token),
  });
}

export interface DeletePosterResponse {
  status: "success";
  poster_id: string;
}

export async function deleteUserPoster(
  posterId: string,
  token: string,
): Promise<DeletePosterResponse> {
  return api.delete<DeletePosterResponse>(`/poster/${posterId}`, {
    headers: requireAuthHeadersFromToken(token),
  });
}

import type {
  EventDetail,
  EventsQuery,
  EventsResponse,
} from "@localpulse/api-contracts";
import { api } from "./client";
import { objectToQueryString, type ParamRecord } from "@/utils/url";

export async function fetchEvents(
  query: EventsQuery = {},
): Promise<EventsResponse> {
  const queryString = objectToQueryString(query as unknown as ParamRecord);
  return api.get<EventsResponse>(`/events${queryString}`);
}

export async function fetchEventDetail(
  posterId: string,
  options?: { cache?: RequestCache },
): Promise<EventDetail | null> {
  const requestOptions: { cache?: RequestCache } = {};
  if (options?.cache) {
    requestOptions.cache = options.cache;
  }
  return api.get<EventDetail>(`/events/${posterId}`, requestOptions);
}

export async function fetchEventDetailBySlug(
  eventSlug: string,
  options?: {
    citySlug?: string | null;
    cache?: RequestCache;
  },
): Promise<EventDetail | null> {
  const requestOptions: { cache?: RequestCache } = {};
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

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

const DAY_PAGE_SIZE = 100;
const DAY_MAX_PAGES = 10;

/** Every event on one day. The API pages by start time, so stopping early drops the evening. */
export async function fetchEventsOnDay(day: string): Promise<EventsResponse["events"]> {
  const events: EventsResponse["events"] = [];
  for (let page = 0; page < DAY_MAX_PAGES; page += 1) {
    const res = await fetchEvents({
      date_from: day,
      date_to: day,
      limit: DAY_PAGE_SIZE,
      offset: page * DAY_PAGE_SIZE,
    });
    events.push(...res.events);
    if (!res.has_more) break;
  }
  return events;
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

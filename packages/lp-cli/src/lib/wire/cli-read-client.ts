import type {
  CatalogResponse,
  EventDetail,
  EventsResponse,
} from "@localpulse/api-contracts";

import { CliApiError, extractApiErrorMessage, parseApiJsonBody } from "./api-response";
import { buildApiUrl } from "./api-url";

export interface EventsListParams {
  city?: string;
  kind?: string;
  free?: boolean;
  dateFrom?: string;
  dateTo?: string;
  limit?: number;
  offset?: number;
}

async function getJson<T>(apiUrl: string, path: string): Promise<T> {
  const response = await fetch(buildApiUrl(apiUrl, path), {
    method: "GET",
    headers: { Accept: "application/json" },
  });
  const body = await parseApiJsonBody(response);
  if (!response.ok) {
    throw new CliApiError(
      extractApiErrorMessage(body, `Request failed with HTTP ${response.status}.`),
      { httpStatus: response.status, body },
    );
  }
  return body as T;
}

export async function fetchCatalog(apiUrl: string): Promise<CatalogResponse> {
  return getJson<CatalogResponse>(apiUrl, "/catalog.json");
}

export async function fetchEventsList(
  apiUrl: string,
  params: EventsListParams = {},
): Promise<EventsResponse> {
  const qs = new URLSearchParams();
  if (params.city) qs.set("city", params.city);
  if (params.kind) qs.set("kind", params.kind);
  if (params.free) qs.set("free", "true");
  if (params.dateFrom) qs.set("date_from", params.dateFrom);
  if (params.dateTo) qs.set("date_to", params.dateTo);
  if (params.limit !== undefined) qs.set("limit", String(params.limit));
  if (params.offset !== undefined) qs.set("offset", String(params.offset));
  const suffix = qs.toString();
  return getJson<EventsResponse>(
    apiUrl,
    suffix ? `/api/events?${suffix}` : "/api/events",
  );
}

export async function fetchEventDetail(
  apiUrl: string,
  posterId: string,
): Promise<EventDetail> {
  return getJson<EventDetail>(
    apiUrl,
    `/api/events/${encodeURIComponent(posterId)}`,
  );
}

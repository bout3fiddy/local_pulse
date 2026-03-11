import {
  CliApiError,
  type ApiResponseBody,
  extractApiErrorMessage,
  parseApiJsonBody,
} from "./api-response";
import { buildApiUrl } from "./api-url";
import type {
  CliInfoResult,
  EventDetailResult,
  EventSummaryResult,
  IngestDirectivesResult,
  SearchEventsResult,
} from "./cli-read-types";

export async function fetchCliInfo(apiUrl: string): Promise<CliInfoResult> {
  const payload = await getJson(apiUrl, "/api/cli/info", "CLI info failed");
  return parseCliInfoResult(payload);
}

export async function fetchCliDirectives(apiUrl: string): Promise<IngestDirectivesResult> {
  const payload = await getJson(apiUrl, "/api/cli/directives", "CLI directives failed");
  if (typeof payload.directives_version !== "string") {
    throw new Error("Invalid API response: expected directives payload.");
  }
  return payload as IngestDirectivesResult;
}

export async function searchCliEvents(
  apiUrl: string,
  args: {
    query: string;
    city?: string;
    time_intent?: "today" | "weekend";
    timezone?: string;
    limit: number;
    cursor: number;
  },
): Promise<SearchEventsResult> {
  const search = new URLSearchParams({
    query: args.query,
    limit: String(args.limit),
    cursor: String(args.cursor),
  });
  if (args.city) {
    search.set("city", args.city);
  }
  if (args.time_intent) {
    search.set("time_intent", args.time_intent);
  }
  if (args.timezone) {
    search.set("timezone", args.timezone);
  }

  const payload = await getJson(
    apiUrl,
    `/api/cli/events/search?${search.toString()}`,
    "CLI search failed",
  );
  return parseSearchEventsResult(payload);
}

export async function fetchCliEventSummary(
  apiUrl: string,
  posterId: string,
): Promise<EventSummaryResult> {
  const payload = await getJson(
    apiUrl,
    `/api/cli/events/${encodeURIComponent(posterId)}/summary`,
    "CLI event summary failed",
  );
  return parseEventSummaryResult(payload);
}

export async function fetchCliEventDetail(
  apiUrl: string,
  posterId: string,
  sections?: string[],
): Promise<EventDetailResult> {
  const search = new URLSearchParams();
  if (sections && sections.length > 0) {
    search.set("sections", sections.join(","));
  }
  const suffix = search.size > 0 ? `?${search.toString()}` : "";
  const payload = await getJson(
    apiUrl,
    `/api/cli/events/${encodeURIComponent(posterId)}${suffix}`,
    "CLI event detail failed",
  );
  return parseEventDetailResult(payload);
}

async function getJson(
  apiUrl: string,
  path: string,
  fallbackMessage: string,
): Promise<ApiResponseBody> {
  const response = await fetch(buildApiUrl(apiUrl, path), {
    method: "GET",
    headers: {
      accept: "application/json",
    },
  });

  const payload = await parseApiJsonBody(response);
  if (!response.ok) {
    throw new CliApiError(extractApiErrorMessage(payload, `${fallbackMessage} (${response.status})`), {
      httpStatus: response.status,
      body: payload,
    });
  }
  return payload;
}

function parseCliInfoResult(payload: ApiResponseBody): CliInfoResult {
  const result = payload as Partial<CliInfoResult>;
  if (
    typeof result.version !== "string" ||
    result.mode !== "read_write" ||
    result.surface !== "rest" ||
    typeof result.ingest_directives_version !== "string"
  ) {
    throw new Error("Invalid API response: expected CLI info payload.");
  }
  return result as CliInfoResult;
}

function parseSearchEventsResult(payload: ApiResponseBody): SearchEventsResult {
  const result = payload as Partial<SearchEventsResult>;
  if (
    !Array.isArray(result.results) ||
    typeof result.cursor !== "number" ||
    (typeof result.next_cursor !== "number" && result.next_cursor !== null)
  ) {
    throw new Error("Invalid API response: expected CLI search payload.");
  }
  return result as SearchEventsResult;
}

function parseEventSummaryResult(payload: ApiResponseBody): EventSummaryResult {
  const result = payload as Partial<EventSummaryResult>;
  if (
    typeof result.poster_id !== "string" ||
    (typeof result.title !== "string" && result.title !== null) ||
    (typeof result.event_datetime !== "string" && result.event_datetime !== null) ||
    (typeof result.location !== "string" && result.location !== null) ||
    (typeof result.venue_city !== "string" && result.venue_city !== null) ||
    !Array.isArray(result.performers) ||
    typeof result.frontend_url !== "string"
  ) {
    throw new Error("Invalid API response: expected CLI event summary payload.");
  }
  return result as EventSummaryResult;
}

function parseEventDetailResult(payload: ApiResponseBody): EventDetailResult {
  const result = payload as Partial<EventDetailResult>;
  if (
    typeof result.poster_id !== "string" ||
    typeof result.frontend_url !== "string" ||
    !isRecord(result.sections) ||
    !Array.isArray(result.available_sections)
  ) {
    throw new Error("Invalid API response: expected CLI event detail payload.");
  }
  return result as EventDetailResult;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

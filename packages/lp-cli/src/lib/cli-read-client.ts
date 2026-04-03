import {
  CliApiError,
  type ApiResponseBody,
  extractApiErrorMessage,
  parseApiJsonBody,
} from "./api-response";
import { buildApiUrl } from "./api-url";
import type {
  CliInfoResult,
  DraftListItem,
  DraftStatus,
  EditableResult,
  SearchEventsResult,
} from "./cli-read-types";

export async function fetchCliInfo(apiUrl: string): Promise<CliInfoResult> {
  const payload = await getJson(apiUrl, "/api/cli/info", "CLI info failed");
  return parseCliInfoResult(payload);
}

export async function searchCliEvents(
  apiUrl: string,
  args: {
    query: string;
    city?: string;
    time_intent?: "today" | "weekend" | "upcoming";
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

export async function fetchDrafts(
  apiUrl: string,
  token: string,
  status?: DraftStatus,
): Promise<DraftListItem[]> {
  const path = status ? `/api/drafts?status=${encodeURIComponent(status)}` : "/api/drafts";
  const response = await fetch(buildApiUrl(apiUrl, path), {
    method: "GET",
    headers: {
      accept: "application/json",
      authorization: `Bearer ${token}`,
    },
  });

  const text = await response.text();
  let parsed: unknown;
  try {
    parsed = JSON.parse(text);
  } catch {
    throw new CliApiError("Drafts fetch returned non-JSON response", { httpStatus: response.status });
  }

  if (!response.ok) {
    const body = typeof parsed === "object" && parsed !== null && !Array.isArray(parsed) ? parsed as ApiResponseBody : undefined;
    throw new CliApiError(extractApiErrorMessage(body ?? {}, `Drafts fetch failed (${response.status})`), {
      httpStatus: response.status,
      body,
    });
  }

  if (!Array.isArray(parsed)) {
    throw new Error("Invalid API response: expected drafts array.");
  }
  return parsed as DraftListItem[];
}

export async function fetchEditable(
  apiUrl: string,
  token: string,
  posterId: string,
): Promise<EditableResult> {
  const response = await fetch(
    buildApiUrl(apiUrl, `/api/cli/events/${encodeURIComponent(posterId)}/editable`),
    {
      method: "GET",
      headers: {
        accept: "application/json",
        authorization: `Bearer ${token}`,
      },
    },
  );

  const payload = await parseApiJsonBody(response);
  if (!response.ok) {
    throw new CliApiError(
      extractApiErrorMessage(payload, `Fetch editable failed (${response.status})`),
      { httpStatus: response.status, body: payload },
    );
  }
  return payload as unknown as EditableResult;
}

export async function patchEvent(
  apiUrl: string,
  token: string,
  posterId: string,
  fields: Record<string, unknown>,
): Promise<ApiResponseBody> {
  const response = await fetch(
    buildApiUrl(apiUrl, `/api/events/${encodeURIComponent(posterId)}`),
    {
      method: "PATCH",
      headers: {
        "content-type": "application/json",
        accept: "application/json",
        authorization: `Bearer ${token}`,
      },
      body: JSON.stringify(fields),
    },
  );

  const payload = await parseApiJsonBody(response);
  if (!response.ok) {
    throw new CliApiError(
      extractApiErrorMessage(payload, `Patch event failed (${response.status})`),
      { httpStatus: response.status, body: payload },
    );
  }
  return payload;
}

export async function patchEntity(
  apiUrl: string,
  token: string,
  posterId: string,
  entityId: string,
  fields: Record<string, unknown>,
): Promise<ApiResponseBody> {
  const response = await fetch(
    buildApiUrl(apiUrl, `/api/poster/${encodeURIComponent(posterId)}/entity/${encodeURIComponent(entityId)}`),
    {
      method: "PATCH",
      headers: {
        "content-type": "application/json",
        accept: "application/json",
        authorization: `Bearer ${token}`,
      },
      body: JSON.stringify(fields),
    },
  );

  const payload = await parseApiJsonBody(response);
  if (!response.ok) {
    throw new CliApiError(
      extractApiErrorMessage(payload, `Patch entity failed (${response.status})`),
      { httpStatus: response.status, body: payload },
    );
  }
  return payload;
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

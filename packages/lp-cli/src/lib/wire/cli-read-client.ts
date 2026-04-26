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
import {
  CliInfoSchema,
  CliSearchResponseSchema,
  type Draft,
} from "@localpulse/api-contracts";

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
  const parsed = CliInfoSchema.safeParse(payload);
  if (!parsed.success) {
    throw new Error(`Invalid API response: expected CLI info payload (${formatZodFailure(parsed.error.issues)}).`);
  }
  return parsed.data;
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
  const payload = await authedJson(
    apiUrl, token, "GET",
    `/api/cli/events/${encodeURIComponent(posterId)}/editable`,
    "Fetch editable failed",
  );
  return payload as unknown as EditableResult;
}

export async function patchEvent(
  apiUrl: string,
  token: string,
  posterId: string,
  fields: Record<string, unknown>,
): Promise<ApiResponseBody> {
  return authedJson(
    apiUrl, token, "PATCH",
    `/api/events/${encodeURIComponent(posterId)}`,
    "Patch event failed",
    fields,
  );
}

export interface ReplaceEntitiesResult {
  readonly status: string;
  readonly count: number;
}

export async function replaceEventEntities(
  apiUrl: string,
  token: string,
  posterId: string,
  entities: unknown[],
): Promise<ReplaceEntitiesResult> {
  const payload = await authedJson(
    apiUrl, token, "PUT",
    `/api/events/${encodeURIComponent(posterId)}/entities`,
    "Replace entities failed",
    { entities },
  );
  return payload as unknown as ReplaceEntitiesResult;
}

export async function fetchDraft(
  apiUrl: string,
  token: string,
  draftId: string,
): Promise<Draft> {
  const payload = await authedJson(
    apiUrl, token, "GET",
    `/api/drafts/${encodeURIComponent(draftId)}`,
    "Fetch draft failed",
  );
  return payload as unknown as Draft;
}

export async function patchDraft(
  apiUrl: string,
  token: string,
  draftId: string,
  fields: Record<string, unknown>,
): Promise<Draft> {
  const payload = await authedJson(
    apiUrl, token, "PATCH",
    `/api/drafts/${encodeURIComponent(draftId)}`,
    "Patch draft failed",
    fields,
  );
  return payload as unknown as Draft;
}

async function authedJson(
  apiUrl: string,
  token: string,
  method: string,
  path: string,
  fallbackMessage: string,
  body?: Record<string, unknown>,
): Promise<ApiResponseBody> {
  const headers: Record<string, string> = {
    accept: "application/json",
    authorization: `Bearer ${token}`,
  };
  if (body) headers["content-type"] = "application/json";

  const response = await fetch(buildApiUrl(apiUrl, path), {
    method,
    headers,
    body: body ? JSON.stringify(body) : undefined,
  });

  const payload = await parseApiJsonBody(response);
  if (!response.ok) {
    throw new CliApiError(
      extractApiErrorMessage(payload, `${fallbackMessage} (${response.status})`),
      { httpStatus: response.status, body: payload },
    );
  }
  return payload;
}

function parseSearchEventsResult(payload: ApiResponseBody): SearchEventsResult {
  const parsed = CliSearchResponseSchema.safeParse(payload);
  if (!parsed.success) {
    throw new Error(`Invalid API response: expected CLI search payload (${formatZodFailure(parsed.error.issues)}).`);
  }
  return parsed.data;
}

function formatZodFailure(issues: readonly { path: (string | number)[]; message: string }[]): string {
  const first = issues[0];
  if (!first) return "unknown validation failure";
  const path = first.path.length > 0 ? first.path.join(".") : "<root>";
  return `${path}: ${first.message}`;
}

import { access, readFile } from "node:fs/promises";
import { basename, extname } from "node:path";

import { buildApiUrl, normalizeApiUrl } from "./api-url";

export type IngestUploadOptions = {
  file: string;
  urls?: string[];
  city?: string;
  venuePlaceId?: string;
  context?: string;
  ticketUrl?: string;
  title?: string;
  datetime?: string;
  venue?: string;
  venueCity?: string;
  extraMedia?: string[];
  draftId?: string;
  primaryMediaType?: "image" | "video";
  primarySortOrder?: number;
  dryRun?: boolean;
};

type ApiResponseBody = Record<string, unknown> & {
  detail?: unknown;
  error?: unknown;
};

export type UploadDryRunResult = {
  dry_run: true;
  valid: true;
  file: string;
  extra_media_count: number;
  api_url: string;
};

export type UploadPosterResult = {
  success: boolean;
  accepted: boolean;
  run_id: string | null;
  poster_id: string | null;
  poster_url: string | null;
  event_url: string | null;
  existing_event_url: string | null;
  event_title: string | null;
  venue_name: string | null;
  is_duplicate: boolean;
  duplicate_similarity: number | null;
  processing_time: number;
  vision_completed: boolean;
  message: string;
};

export type UploadResult = UploadDryRunResult | UploadPosterResult;

export type RunStatusResult = {
  run_id: string;
  poster_id: string;
  status: string;
  is_ready: boolean;
  is_processing: boolean;
  is_rejected: boolean;
  rejection_reason: string | null;
  is_failed: boolean;
  failed_reason: string | null;
  title: string | null;
  published: boolean;
  event_url: string | null;
  terminal: boolean;
};

export type VerifyCliTokenResult = {
  email: string;
  authenticated?: boolean;
};

export class CliApiError extends Error {
  readonly httpStatus: number;
  readonly body?: ApiResponseBody;

  constructor(message: string, options: { httpStatus: number; body?: ApiResponseBody }) {
    super(message);
    this.name = "CliApiError";
    this.httpStatus = options.httpStatus;
    this.body = options.body;
  }
}

export async function uploadPoster(
  apiUrl: string,
  token: string,
  options: IngestUploadOptions,
): Promise<UploadResult> {
  await validateIngestOptions(options);
  if (options.dryRun) {
    return {
      dry_run: true,
      valid: true,
      file: options.file,
      extra_media_count: options.extraMedia?.length ?? 0,
      api_url: normalizeApiUrl(apiUrl),
    };
  }

  const form = new FormData();
  form.set("file", await fileToUpload(options.file));
  if (options.urls?.length) {
    form.set("user_provided_urls", JSON.stringify(options.urls));
  }
  setOptionalField(form, "location_hint", options.city);
  setOptionalField(form, "venue_place_id", options.venuePlaceId);
  setOptionalField(form, "extra_context", options.context);
  setOptionalField(form, "ticketing_url", options.ticketUrl);
  setOptionalField(form, "event_title", options.title);
  setOptionalField(form, "event_datetime", options.datetime);
  setOptionalField(form, "venue_name", options.venue);
  setOptionalField(form, "venue_city", options.venueCity);
  setOptionalField(form, "draft_id", options.draftId);
  setOptionalField(form, "primary_media_type", options.primaryMediaType);
  if (typeof options.primarySortOrder === "number") {
    form.set("primary_sort_order", String(options.primarySortOrder));
  }

  if (options.extraMedia?.length) {
    const mediaTypes: string[] = [];
    const mediaOrder: number[] = [];
    for (const [index, path] of options.extraMedia.entries()) {
      form.append("media_files", await fileToUpload(path));
      mediaTypes.push(detectMediaType(path));
      mediaOrder.push(index + 1);
    }
    form.set("media_types", JSON.stringify(mediaTypes));
    form.set("media_order", JSON.stringify(mediaOrder));
  }

  const response = await fetch(buildApiUrl(apiUrl, "/api/v1/upload"), {
    method: "POST",
    headers: {
      authorization: `Bearer ${token}`,
      accept: "application/json",
    },
    body: form,
  });

  const payload = await parseJsonResponse(response);
  if (!response.ok) {
    throw new CliApiError(extractApiErrorMessage(payload, `Upload failed (${response.status})`), {
      httpStatus: response.status,
      body: payload,
    });
  }

  return parseUploadPosterResult(payload);
}

export async function fetchRunStatus(
  apiUrl: string,
  token: string,
  runId: string,
): Promise<RunStatusResult> {
  const response = await fetch(buildApiUrl(apiUrl, `/api/v1/runs/${encodeURIComponent(runId)}/status`), {
    method: "GET",
    headers: {
      authorization: `Bearer ${token}`,
      accept: "application/json",
    },
  });

  const payload = await parseJsonResponse(response);
  if (!response.ok) {
    throw new CliApiError(extractApiErrorMessage(payload, `Run status failed (${response.status})`), {
      httpStatus: response.status,
      body: payload,
    });
  }

  return parseRunStatusResult(payload);
}

export async function verifyCliToken(
  apiUrl: string,
  token: string,
): Promise<VerifyCliTokenResult> {
  const response = await fetch(buildApiUrl(apiUrl, "/api/v1/token/verify"), {
    method: "GET",
    headers: {
      authorization: `Bearer ${token}`,
      accept: "application/json",
    },
  });

  const payload = await parseJsonResponse(response);
  if (!response.ok) {
    throw new CliApiError(extractApiErrorMessage(payload, `Token verification failed (${response.status})`), {
      httpStatus: response.status,
      body: payload,
    });
  }

  return parseVerifyCliTokenResult(payload);
}

async function validateIngestOptions(options: IngestUploadOptions): Promise<void> {
  await assertReadableFile(options.file, "file");

  if (typeof options.primarySortOrder === "number" && options.primarySortOrder < 0) {
    throw new Error("`--primary-sort-order` must be >= 0.");
  }

  if (options.extraMedia && options.extraMedia.length > 2) {
    throw new Error("`--extra-media` supports at most 2 files.");
  }

  for (const [index, file] of (options.extraMedia ?? []).entries()) {
    await assertReadableFile(file, `extra-media[${index}]`);
  }
}

async function assertReadableFile(path: string, label: string): Promise<void> {
  if (!path.trim()) {
    throw new Error(`\`${label}\` is required.`);
  }

  try {
    await access(path);
  } catch {
    throw new Error(`File not found: ${path}`);
  }
}

async function fileToUpload(path: string): Promise<File> {
  const bytes = await readFile(path);
  return new File([bytes], basename(path), { type: mimeTypeForPath(path) });
}

function setOptionalField(form: FormData, key: string, value: string | undefined): void {
  if (value?.trim()) {
    form.set(key, value.trim());
  }
}

function detectMediaType(path: string): "image" | "video" {
  const extension = extname(path).toLowerCase();
  return VIDEO_EXTENSIONS.has(extension) ? "video" : "image";
}

function mimeTypeForPath(path: string): string {
  const extension = extname(path).toLowerCase();
  return MIME_BY_EXTENSION[extension] ?? (
    detectMediaType(path) === "video" ? "video/mp4" : "image/jpeg"
  );
}

function extractApiErrorMessage(payload: ApiResponseBody, fallback: string): string {
  if (typeof payload.detail === "string") {
    return payload.detail;
  }
  if (typeof payload.error === "string") {
    return payload.error;
  }
  return fallback;
}

function parseUploadPosterResult(payload: ApiResponseBody): UploadPosterResult {
  const result = payload as Partial<UploadPosterResult>;
  if (
    !isBoolean(result.success) ||
    !isBoolean(result.accepted) ||
    !isNullableString(result.run_id) ||
    !isNullableString(result.poster_id) ||
    !isNullableString(result.poster_url) ||
    !isNullableString(result.event_url) ||
    !isNullableString(result.existing_event_url) ||
    !isNullableString(result.event_title) ||
    !isNullableString(result.venue_name) ||
    !isBoolean(result.is_duplicate) ||
    !isNullableNumber(result.duplicate_similarity) ||
    !isNumber(result.processing_time) ||
    !isBoolean(result.vision_completed) ||
    !isString(result.message)
  ) {
    throw new Error("Invalid API response: expected upload result payload.");
  }
  return result as UploadPosterResult;
}

function parseRunStatusResult(payload: ApiResponseBody): RunStatusResult {
  const result = payload as Partial<RunStatusResult>;
  if (
    !isString(result.run_id) ||
    !isString(result.poster_id) ||
    !isString(result.status) ||
    !isBoolean(result.is_ready) ||
    !isBoolean(result.is_processing) ||
    !isBoolean(result.is_rejected) ||
    !isNullableString(result.rejection_reason) ||
    !isBoolean(result.is_failed) ||
    !isNullableString(result.failed_reason) ||
    !isNullableString(result.title) ||
    !isBoolean(result.published) ||
    !isNullableString(result.event_url) ||
    !isBoolean(result.terminal)
  ) {
    throw new Error("Invalid API response: expected run-status payload.");
  }
  return result as RunStatusResult;
}

function parseVerifyCliTokenResult(payload: ApiResponseBody): VerifyCliTokenResult {
  const result = payload as Partial<VerifyCliTokenResult>;
  if (!isString(result.email) || !isOptionalBoolean(result.authenticated)) {
    throw new Error("Invalid API response: expected token verification payload.");
  }
  return result as VerifyCliTokenResult;
}

function isString(value: unknown): value is string {
  return typeof value === "string";
}

function isNullableString(value: unknown): value is string | null {
  return typeof value === "string" || value === null;
}

function isBoolean(value: unknown): value is boolean {
  return typeof value === "boolean";
}

function isOptionalBoolean(value: unknown): value is boolean | undefined {
  return typeof value === "boolean" || typeof value === "undefined";
}

function isNumber(value: unknown): value is number {
  return typeof value === "number";
}

function isNullableNumber(value: unknown): value is number | null {
  return typeof value === "number" || value === null;
}

async function parseJsonResponse(response: Response): Promise<ApiResponseBody> {
  const text = await response.text();
  if (!text.trim()) {
    return {};
  }

  let parsed: unknown;
  try {
    parsed = JSON.parse(text) as unknown;
  } catch {
    const body = text.slice(0, 200);
    if (!response.ok) {
      throw new CliApiError("API returned a non-JSON error response", {
        httpStatus: response.status,
        body: body ? { bodySnippet: body } : undefined,
      });
    }
    throw new Error("API returned a non-JSON response");
  }

  if (!isApiResponseBody(parsed)) {
    if (!response.ok) {
      throw new CliApiError("API returned a non-object error response", {
        httpStatus: response.status,
      });
    }
    throw new Error("API returned a non-object JSON response");
  }

  return parsed;
}

function isApiResponseBody(value: unknown): value is ApiResponseBody {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

const VIDEO_EXTENSIONS = new Set([".mp4", ".mov", ".m4v", ".webm"]);

const MIME_BY_EXTENSION: Record<string, string> = {
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".png": "image/png",
  ".webp": "image/webp",
  ".mp4": "video/mp4",
  ".mov": "video/quicktime",
  ".m4v": "video/x-m4v",
  ".webm": "video/webm",
};

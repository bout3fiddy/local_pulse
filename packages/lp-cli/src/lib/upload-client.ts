import { access, readFile } from "node:fs/promises";
import { basename, extname } from "node:path";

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

export class CliApiError extends Error {
  readonly httpStatus: number;
  readonly body?: Record<string, unknown>;

  constructor(message: string, options: { httpStatus: number; body?: Record<string, unknown> }) {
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
): Promise<Record<string, unknown>> {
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

  const response = await fetch(`${normalizeApiUrl(apiUrl)}/api/v1/upload`, {
    method: "POST",
    headers: {
      authorization: `Bearer ${token}`,
      accept: "application/json",
    },
    body: form,
  });

  const payload = await parseJsonResponse(response);
  if (!response.ok) {
    const detail =
      typeof payload.detail === "string"
        ? payload.detail
        : typeof payload.error === "string"
          ? payload.error
          : `Upload failed (${response.status})`;
    throw new CliApiError(detail, {
      httpStatus: response.status,
      body: payload,
    });
  }

  return payload;
}

export async function fetchRunStatus(
  apiUrl: string,
  token: string,
  runId: string,
): Promise<Record<string, unknown>> {
  const response = await fetch(
    `${normalizeApiUrl(apiUrl)}/api/v1/runs/${encodeURIComponent(runId)}/status`,
    {
      method: "GET",
      headers: {
        authorization: `Bearer ${token}`,
        accept: "application/json",
      },
    },
  );

  const payload = await parseJsonResponse(response);
  if (!response.ok) {
    const detail =
      typeof payload.detail === "string"
        ? payload.detail
        : typeof payload.error === "string"
          ? payload.error
          : `Run status failed (${response.status})`;
    throw new CliApiError(detail, {
      httpStatus: response.status,
      body: payload,
    });
  }

  return payload;
}

export async function verifyCliToken(
  apiUrl: string,
  token: string,
): Promise<Record<string, unknown>> {
  const response = await fetch(`${normalizeApiUrl(apiUrl)}/api/v1/token/verify`, {
    method: "GET",
    headers: {
      authorization: `Bearer ${token}`,
      accept: "application/json",
    },
  });

  const payload = await parseJsonResponse(response);
  if (!response.ok) {
    const detail =
      typeof payload.detail === "string"
        ? payload.detail
        : typeof payload.error === "string"
          ? payload.error
          : `Token verification failed (${response.status})`;
    throw new CliApiError(detail, {
      httpStatus: response.status,
      body: payload,
    });
  }

  return payload;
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

function normalizeApiUrl(apiUrl: string): string {
  return apiUrl.replace(/\/+$/, "");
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

async function parseJsonResponse(response: Response): Promise<Record<string, unknown>> {
  const text = await response.text();
  if (!text.trim()) {
    return {};
  }

  try {
    return JSON.parse(text) as Record<string, unknown>;
  } catch {
    return { detail: text };
  }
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

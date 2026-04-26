import { readFile } from "node:fs/promises";
import { basename, extname } from "node:path";

import {
  CliApiError,
  type ApiResponseBody,
  extractApiErrorMessage,
  parseApiJsonBody,
} from "./api-response";
import { buildApiUrl } from "./api-url";
import {
  EXTENSION_TO_CONTENT_TYPE,
  isVideoExtension,
  type EventDraftData,
} from "@localpulse/api-contracts";

export { CliApiError } from "./api-response";

export type VerifyCliTokenResult = {
  email: string;
  authenticated?: boolean;
};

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

  const payload = await parseApiJsonBody(response);
  if (!response.ok) {
    throw new CliApiError(extractApiErrorMessage(payload, `Token verification failed (${response.status})`), {
      httpStatus: response.status,
      body: payload,
    });
  }

  return parseVerifyCliTokenResult(payload);
}

async function fileToUpload(path: string, prefetched?: Buffer): Promise<File> {
  const bytes = prefetched ?? (await readFile(path));
  // Aliasing avoids the typed-array copy constructor (a fresh
  // `new Uint8Array(buf)` would memcpy 5MB+ posters per upload).
  // The cast is safe: `readFile` never returns a `SharedArrayBuffer`,
  // but TS widens `Buffer.buffer` to `ArrayBufferLike` and Bun-strict
  // `BlobPart` requires an `ArrayBuffer`-backed view.
  const view = new Uint8Array(
    bytes.buffer as ArrayBuffer,
    bytes.byteOffset,
    bytes.byteLength,
  );
  return new File([view], basename(path), {
    type: mimeTypeForPath(path),
  });
}

export function detectMediaType(path: string): "image" | "video" {
  const extension = extname(path).toLowerCase();
  return isVideoExtension(extension) ? "video" : "image";
}

function mimeTypeForPath(path: string): string {
  const extension = extname(path).toLowerCase();
  return EXTENSION_TO_CONTENT_TYPE[extension] ?? (
    detectMediaType(path) === "video" ? "video/mp4" : "image/jpeg"
  );
}

function parseVerifyCliTokenResult(payload: ApiResponseBody): VerifyCliTokenResult {
  const result = payload as Partial<VerifyCliTokenResult>;
  if (typeof result.email !== "string") {
    throw new Error("Invalid API response: expected token verification payload.");
  }
  return result as VerifyCliTokenResult;
}

// --- Draft flow ---

export type DraftMediaResult = {
  id: string;
  draft_id: string;
  media_type: string;
  storage_path: string;
  sort_order: number;
  is_primary: boolean;
};

export async function uploadDraftMedia(
  apiUrl: string,
  token: string,
  draftId: string,
  filePath: string,
  options: {
    mediaType: "image" | "video";
    sortOrder: number;
    isPrimary: boolean;
    /** Pass pre-read bytes to skip a second `readFile` — the caller may
     * have already read the file to compute its sha256. */
    prefetchedBytes?: Buffer;
  },
): Promise<DraftMediaResult> {
  const form = new FormData();
  form.set("file", await fileToUpload(filePath, options.prefetchedBytes));
  form.set("media_type", options.mediaType);
  form.set("sort_order", String(options.sortOrder));
  form.set("is_primary", options.isPrimary ? "true" : "false");

  const response = await fetch(buildApiUrl(apiUrl, `/api/drafts/${draftId}/media`), {
    method: "POST",
    headers: {
      authorization: `Bearer ${token}`,
      accept: "application/json",
    },
    body: form,
  });

  const payload = await parseApiJsonBody(response);
  if (!response.ok) {
    throw new CliApiError(extractApiErrorMessage(payload, `Draft media upload failed (${response.status})`), {
      httpStatus: response.status,
      body: payload,
    });
  }
  return payload as DraftMediaResult;
}

// ---------------------------------------------------------------------------
// Publish transport helpers used by `localpulse events publish` / `drafts create`
// and shared with the webapp Create Draft form.
// ---------------------------------------------------------------------------

export type CreateEventDraftResult = {
  id: string;
  status: string;
  /** Set to "existing" when the backend returned a pre-existing active draft
   * with the same (user_email, primary_poster_sha256). CLI callers surface
   * this as "Continuing existing draft <id>" and skip the media upload. */
  collision?: "existing";
};

export type PublishDraftResult = {
  status: string;
  poster_id: string;
  event_url: string;
  is_duplicate: boolean;
};

/**
 * POST /api/drafts. Pass `primaryPosterSha256` to collapse duplicate active
 * drafts for the same user onto the existing row (Fix 5). On collision the
 * response carries `{ draft, collision: "existing" }`; we flatten that to
 * the same shape a fresh-create returns so callers can treat both paths
 * identically.
 */
export async function createEventDraft(
  apiUrl: string,
  token: string,
  options: { primaryPosterSha256?: string | null } = {},
): Promise<CreateEventDraftResult> {
  const body: Record<string, unknown> = {};
  if (options.primaryPosterSha256) {
    body.primary_poster_sha256 = options.primaryPosterSha256;
  }
  const response = await fetch(buildApiUrl(apiUrl, "/api/drafts"), {
    method: "POST",
    headers: {
      authorization: `Bearer ${token}`,
      "content-type": "application/json",
      accept: "application/json",
    },
    body: JSON.stringify(body),
  });
  const payload = await parseApiJsonBody(response);
  if (!response.ok) {
    throw new CliApiError(
      extractApiErrorMessage(payload, `Draft creation failed (${response.status})`),
      { httpStatus: response.status, body: payload },
    );
  }
  if (isCollisionEnvelope(payload)) {
    return {
      id: payload.draft.id,
      status: payload.draft.status ?? "uploading",
      collision: "existing",
    };
  }
  return payload as CreateEventDraftResult;
}

function isCollisionEnvelope(
  payload: unknown,
): payload is { draft: { id: string; status?: string }; collision: "existing" } {
  if (typeof payload !== "object" || payload === null) return false;
  const obj = payload as Record<string, unknown>;
  if (obj.collision !== "existing") return false;
  const draft = obj.draft;
  return typeof draft === "object" && draft !== null && typeof (draft as Record<string, unknown>).id === "string";
}

/**
 * PATCH /api/drafts/{id} with the full event JSON in `event_data`.
 * The backend stores it in the JSONB column for the publish step to consume.
 */
export async function patchDraftEventData(
  apiUrl: string,
  token: string,
  draftId: string,
  eventData: EventDraftData,
  options?: { status?: string },
): Promise<void> {
  const body: Record<string, unknown> = { event_data: eventData };
  if (options?.status) {
    body.status = options.status;
  }
  const response = await fetch(buildApiUrl(apiUrl, `/api/drafts/${draftId}`), {
    method: "PATCH",
    headers: {
      authorization: `Bearer ${token}`,
      "content-type": "application/json",
      accept: "application/json",
    },
    body: JSON.stringify(body),
  });
  if (!response.ok) {
    const payload = await parseApiJsonBody(response);
    throw new CliApiError(
      extractApiErrorMessage(payload, `Draft event_data PATCH failed (${response.status})`),
      { httpStatus: response.status, body: payload },
    );
  }
}

/**
 * POST /api/drafts/{id}/publish — runs PublishService synchronously and
 * returns the canonical event URL on success.
 */
export async function publishDraft(
  apiUrl: string,
  token: string,
  draftId: string,
): Promise<PublishDraftResult> {
  const response = await fetch(buildApiUrl(apiUrl, `/api/drafts/${draftId}/publish`), {
    method: "POST",
    headers: {
      authorization: `Bearer ${token}`,
      accept: "application/json",
    },
  });
  const payload = await parseApiJsonBody(response);
  if (!response.ok) {
    throw new CliApiError(
      extractApiErrorMessage(payload, `Publish failed (${response.status})`),
      { httpStatus: response.status, body: payload },
    );
  }
  return payload as PublishDraftResult;
}

/**
 * DELETE /api/drafts/{id} — removes a draft and its uploaded media.
 * Used for cleanup when media upload or event_data patch fails.
 */
export async function deleteDraft(
  apiUrl: string,
  token: string,
  draftId: string,
): Promise<void> {
  const response = await fetch(buildApiUrl(apiUrl, `/api/drafts/${draftId}`), {
    method: "DELETE",
    headers: {
      authorization: `Bearer ${token}`,
      accept: "application/json",
    },
  });
  if (!response.ok) {
    const payload = await parseApiJsonBody(response);
    throw new CliApiError(
      extractApiErrorMessage(payload, `Draft cleanup failed (${response.status})`),
      { httpStatus: response.status, body: payload },
    );
  }
}

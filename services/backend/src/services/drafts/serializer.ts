/**
 * Draft row serializer.
 *
 * Port of `_serialize_draft_row_with_primary_media` + `serialize_draft_row`
 * + `_serialize_draft_media_row` from
 * `src/local_pulse/public_runtime/services/draft_service.py`
 * and `api/draft_routes.py`.
 *
 * Responsibilities:
 *   - Parse JSONB columns (`urls`, `metadata`, `event_data`) defensively
 *     — historical rows may carry strings that slipped past the JSONB
 *     adapter in very old migrations.
 *   - Strip the internal query-alias columns
 *     (`primary_media_storage_path`, `primary_media_preview_path`,
 *     `primary_media_type`) before returning to the client.
 *   - Pair signed URLs for the primary media (full-res + 480px WebP).
 *
 * The output shape matches `DraftSchema` from `@localpulse/api-contracts`
 * + the `DraftMediaSchema` signed-URL shape.
 */

import type { Draft, DraftMedia } from "@localpulse/api-contracts";

import type { DraftMediaSignedUrlDeps } from "./signed-url";
import { buildSignedMediaUrlPair } from "./signed-url";

// ---------------------------------------------------------------------------
// JSON-field normalization — byte-compatible with the Python helpers.
// ---------------------------------------------------------------------------

function parseJsonField(raw: unknown, fieldName: string, draftId: string | null): unknown {
  if (raw === null || raw === undefined) return null;
  if (typeof raw === "object") return raw;
  if (typeof raw === "string") {
    try {
      return JSON.parse(raw);
    } catch (err) {
      console.warn(
        `[drafts] Failed to parse ${fieldName} for draft_id=${draftId}: ${String(err)}`,
      );
      return raw;
    }
  }
  return raw;
}

function normalizeMetadata(
  raw: unknown,
  draftId: string | null,
): Record<string, unknown> | null {
  const parsed = parseJsonField(raw, "metadata", draftId);
  if (parsed === null || parsed === undefined) return null;
  if (typeof parsed === "object" && !Array.isArray(parsed)) {
    return parsed as Record<string, unknown>;
  }
  console.warn(
    `[drafts] Unexpected metadata type for draft_id=${draftId}: ${typeof parsed}`,
  );
  return null;
}

function normalizeUrlsOutput(raw: unknown, draftId: string | null): string[] {
  const parsed = parseJsonField(raw, "urls", draftId);
  if (parsed === null || parsed === undefined) return [];
  if (Array.isArray(parsed)) {
    return parsed
      .filter((u): u is string => typeof u === "string" && u.trim().length > 0)
      .map((u) => u);
  }
  if (typeof parsed === "string") {
    const trimmed = parsed.trim();
    return trimmed ? [trimmed] : [];
  }
  console.warn(
    `[drafts] Unexpected urls type for draft_id=${draftId}: ${typeof parsed}`,
  );
  return [];
}

function toIsoString(value: unknown): string {
  if (value instanceof Date) return value.toISOString();
  if (typeof value === "string") return value;
  return String(value ?? "");
}

// ---------------------------------------------------------------------------
// Row shapes returned by `db/queries/drafts.ts`.
// ---------------------------------------------------------------------------

export interface DraftRowBase {
  readonly id: string;
  readonly user_email: string;
  readonly urls: unknown;
  readonly ticket_url: string | null;
  readonly location_hint: string | null;
  readonly extra_context: string | null;
  readonly status: string;
  readonly error_message: string | null;
  readonly metadata: unknown;
  readonly event_data: unknown;
  readonly created_at: unknown;
  readonly updated_at: unknown;
}

export interface DraftRowWithPrimaryMedia extends DraftRowBase {
  readonly primary_media_storage_path: string | null;
  readonly primary_media_preview_path: string | null;
  readonly primary_media_type: string | null;
}

export interface DraftMediaRowRaw {
  readonly id: string;
  readonly draft_id: string;
  readonly media_type: "image" | "video";
  readonly storage_path: string;
  readonly preview_path: string | null;
  readonly sort_order: number;
  readonly is_primary: boolean;
}

// ---------------------------------------------------------------------------
// Pure serializer — no I/O; callers attach signed URLs separately when
// they have storage wiring.
// ---------------------------------------------------------------------------

export function serializeDraftBase(row: DraftRowBase): Omit<Draft, "primary_media_url" | "primary_media_preview_url"> {
  const draftId = row.id ?? null;
  const metadata = normalizeMetadata(row.metadata, draftId);
  const eventData = parseJsonField(row.event_data, "event_data", draftId);
  return {
    id: String(row.id),
    user_email: row.user_email,
    urls: normalizeUrlsOutput(row.urls, draftId),
    ticket_url: row.ticket_url,
    location_hint: row.location_hint,
    extra_context: row.extra_context,
    status: row.status as Draft["status"],
    error_message: row.error_message,
    metadata,
    // event_data is validated server-side on publish; on read we pass
    // through whatever is stored (may be null for freshly-created drafts).
    event_data: (eventData as Draft["event_data"]) ?? null,
    created_at: toIsoString(row.created_at),
    updated_at: toIsoString(row.updated_at),
  };
}

// ---------------------------------------------------------------------------
// Signed-URL serializers — attach primary-media URLs (list/get) + single
// media-row URLs (media list/upload).
// ---------------------------------------------------------------------------

export async function serializeDraftRowWithPrimaryMedia(
  deps: DraftMediaSignedUrlDeps,
  row: DraftRowWithPrimaryMedia,
): Promise<Draft> {
  const base = serializeDraftBase(row);
  const { mediaUrl, previewUrl } = await buildSignedMediaUrlPair(deps, {
    storagePath: row.primary_media_storage_path,
    previewPath: row.primary_media_preview_path,
    mediaType: row.primary_media_type,
  });
  // Video drafts without a preview get `null` (not the MP4 URL) so the
  // dashboard can render a video placeholder rather than a broken img.
  const isImageLike =
    row.primary_media_type === null || row.primary_media_type === "image";
  return {
    ...base,
    primary_media_url: mediaUrl,
    primary_media_preview_url: previewUrl ?? (isImageLike ? mediaUrl : null),
  };
}

export async function serializeDraftMediaRow(
  deps: DraftMediaSignedUrlDeps,
  row: DraftMediaRowRaw,
): Promise<DraftMedia> {
  const { mediaUrl, previewUrl } = await buildSignedMediaUrlPair(deps, {
    storagePath: row.storage_path,
    previewPath: row.preview_path,
    mediaType: row.media_type,
  });
  return {
    id: String(row.id),
    draft_id: String(row.draft_id),
    media_type: row.media_type,
    storage_path: row.storage_path,
    preview_path: row.preview_path,
    sort_order: Number(row.sort_order ?? 0),
    is_primary: Boolean(row.is_primary),
    media_url: mediaUrl,
    preview_url: previewUrl,
  };
}

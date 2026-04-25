/**
 * `/api/cli/events/{poster_id}/editable` — authenticated CLI helper that
 * returns the subset of event fields the CLI can PATCH. Extracted from
 * `events.ts` to keep per-module LOC under the 500-line guardrail.
 *
 * Semantics:
 *   - 400 when `poster_id` is not a UUID.
 *   - 404 when the poster row is missing.
 *   - 403 when the row exists but `uploaded_by` doesn't match the caller.
 *   - 409 when the poster status isn't in `PUBLISHABLE_STATUSES`.
 *   - 200 with `{poster_id, event, media, endpoints}` otherwise.
 */

import type { EventDetail } from "@localpulse/api-contracts";

import type { PostgresClient } from "../../db/pool";
import { getEventDetail } from "../../services/events/read-service";
import {
  isPublishableStatus,
  ownsByEmail,
} from "../../services/edit/ownership";

import { UUID_RE as EDITABLE_POSTER_UUID_RE } from "../../shared/uuid";
export { EDITABLE_POSTER_UUID_RE };

export class EditableNotFoundError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "EditableNotFoundError";
  }
}
export class EditableForbiddenError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "EditableForbiddenError";
  }
}
export class EditableConflictError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "EditableConflictError";
  }
}

interface EditableRow {
  readonly uploaded_by: string | null;
  readonly status: string | null;
  readonly search_blob: unknown;
  readonly ticketing_url: string | null;
}

async function fetchEditableMetadata(
  sql: PostgresClient,
  posterId: string,
): Promise<EditableRow | null> {
  const rows = await sql<EditableRow[]>`
    SELECT uploaded_by, status, search_blob, ticketing_url
    FROM posters
    WHERE poster_id = ${posterId}
    LIMIT 1
  `;
  return rows[0] ?? null;
}

function extractBlobValue(blob: unknown, key: string): unknown {
  if (!blob || typeof blob !== "object") return null;
  const rec = blob as Record<string, unknown>;
  return rec[key] ?? null;
}

export interface EditablePayload {
  readonly poster_id: string;
  readonly event: Record<string, unknown>;
  readonly media: ReadonlyArray<Record<string, unknown>>;
  readonly endpoints: Readonly<Record<string, string>>;
}

function buildEditablePayload(
  detail: EventDetail,
  meta: EditableRow,
  posterId: string,
): EditablePayload {
  const e = detail.event;
  const event = {
    title: e.title ?? null,
    description: e.description ?? null,
    event_datetime: e.event_datetime ?? null,
    event_datetimes: e.event_datetimes ?? null,
    pricing: (e.pricing as unknown) ?? null,
    is_cancelled: Boolean(e.is_cancelled),
    is_sold_out: Boolean(e.is_sold_out),
    is_postponed: Boolean(e.is_postponed),
    description_paragraphs: e.description_paragraphs ?? null,
    tags: e.tags ?? null,
    lineup_text: e.lineup_text ?? null,
    embed_urls: e.embed_urls ?? null,
    ticketing_url: meta.ticketing_url ?? detail.poster.ticketing_url ?? null,
    venue_city:
      (extractBlobValue(meta.search_blob, "venue_city") as string | null) ??
      null,
    event_type:
      (extractBlobValue(meta.search_blob, "event_type") as string | null) ??
      null,
    entities: detail.entities ?? [],
  };

  const media = (detail.poster_media ?? []).map((m) => ({
    id: m.id,
    poster_id: m.poster_id,
    media_type: m.media_type,
    sort_order: m.sort_order,
    is_primary: m.is_primary,
    media_url: m.media_url ?? null,
    preview_url: m.preview_url ?? null,
  }));

  return {
    poster_id: posterId,
    event,
    media,
    endpoints: {
      patch_event: `PATCH /api/events/${posterId}`,
      upload_media: `POST /api/poster/${posterId}/media`,
      replace_media: `POST /api/poster/${posterId}/media/{media_id}/replace`,
      sync_media: `PUT /api/poster/${posterId}/media`,
      delete_media: `DELETE /api/poster/${posterId}/media/{media_id}`,
      delete_poster: `DELETE /api/poster/${posterId}`,
    },
  };
}

/**
 * Fetch the editable-field payload. Throws one of the Editable* errors on
 * any non-200 mapping — route handlers translate them to the matching HTTP
 * status.
 */
export async function getEditablePayload(
  sql: PostgresClient,
  posterId: string,
  userEmail: string,
): Promise<EditablePayload> {
  const meta = await fetchEditableMetadata(sql, posterId);
  if (!meta) {
    throw new EditableNotFoundError(
      `Poster ${posterId} not found — it may be deleted or never existed. Run \`localpulse search\` to find the correct poster_id.`,
    );
  }
  if (!ownsByEmail(meta.uploaded_by, userEmail)) {
    throw new EditableForbiddenError(
      `Poster ${posterId} is owned by another account — only the original publisher (or an admin) can edit it. Run \`localpulse auth status\` to confirm which account is logged in.`,
    );
  }
  if (!isPublishableStatus(meta.status)) {
    throw new EditableConflictError(
      `Poster ${posterId} is in state \`${meta.status ?? "unknown"}\` — only \`compiled\`/\`ready\` posters can be edited. If still uploading, wait for \`drafts list --json\` to show \`status: ready\`.`,
    );
  }
  const detail = await getEventDetail({
    sql,
    poster_id: posterId,
    owner_email: userEmail,
    include_private: false,
  });
  if (!detail) {
    throw new EditableNotFoundError(
      `Poster ${posterId} exists but its event row is missing — this is a data inconsistency; report it.`,
    );
  }
  return buildEditablePayload(detail, meta, posterId);
}

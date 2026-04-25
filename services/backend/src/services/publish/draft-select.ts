/**
 * `SELECT ... FOR UPDATE` helpers for loading a locked draft during
 * publish. The row lock is what makes publish atomic w.r.t. concurrent
 * edits + concurrent publishes of the same draft. Callers must pass a
 * `TransactionSql` obtained from the enclosing `sql.begin(...)` block.
 */

import type { Sql, TransactionSql } from "postgres";

import {
  DraftNotFoundError,
  InvalidEventDataError,
  MissingDraftMediaError,
} from "./errors";

export interface DraftMediaRow {
  readonly id: number | string;
  readonly draft_id: string;
  readonly media_type: string | null;
  readonly storage_path: string | null;
  readonly preview_path: string | null;
  readonly sort_order: number | null;
  readonly is_primary: boolean | null;
  // width/height/duration_seconds are not stored on poster_draft_media;
  // they become NULL on the reparented poster_media row.
  readonly width?: number | null;
  readonly height?: number | null;
  readonly duration_seconds?: number | null;
}

export interface LockedDraft {
  readonly draft_id: string;
  readonly user_email: string;
  readonly event_data: Record<string, unknown>;
  readonly primary_media_path: string;
  readonly primary_media_type: string;
  readonly media_rows: readonly DraftMediaRow[];
}

interface DraftRow {
  readonly id: string;
  readonly user_email: string;
  readonly event_data: unknown;
}

function parseEventData(raw: unknown): Record<string, unknown> {
  if (raw === null || raw === undefined) {
    throw new InvalidEventDataError(
      "Draft has no `event_data` payload — call `PATCH /api/drafts/:id` with the event JSON before publishing, or use `localpulse publish event.json poster.jpg` end-to-end.",
    );
  }
  if (typeof raw === "object" && !Array.isArray(raw)) {
    return raw as Record<string, unknown>;
  }
  if (typeof raw === "string") {
    try {
      const parsed = JSON.parse(raw) as unknown;
      if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
        return parsed as Record<string, unknown>;
      }
      throw new Error("event_data did not parse to an object");
    } catch (err) {
      throw new InvalidEventDataError(
        `Draft \`event_data\` is not valid JSON (${err instanceof Error ? err.message : String(err)}). Run \`localpulse drafts lint <file>\` locally to iterate, then \`PATCH /api/drafts/:id\` with the fixed JSON.`,
        {
          error: err instanceof Error ? err.message : String(err),
        },
      );
    }
  }
  throw new InvalidEventDataError(
    "Draft `event_data` is the wrong shape (expected object, got array or primitive). Run `localpulse drafts lint <file>` locally to iterate.",
  );
}

export interface DraftVenueSnapshot {
  readonly venueName: string;
  readonly venueCity: string | null;
}

/**
 * Non-locking snapshot of the draft's venue fields, used to call the
 * external Google Places resolver BEFORE opening the publish transaction.
 * Running the 30s-worth of autocomplete+details HTTP under the
 * `FOR UPDATE` row lock risks pool exhaustion and
 * `idle_in_transaction_session_timeout`. Returns `null` when the draft
 * doesn't exist or has no parseable event_data — the caller opens the
 * transaction anyway and lets `selectDraftForUpdate` raise the
 * appropriate error there.
 */
export async function readDraftVenueSnapshot(
  sql: Sql,
  args: { draftId: string; userEmail: string },
): Promise<DraftVenueSnapshot | null> {
  const rows = (await sql.unsafe(
    `
      SELECT event_data
      FROM poster_drafts
      WHERE id = $1
        AND LOWER(TRIM(user_email)) = LOWER(TRIM($2))
    `,
    [args.draftId, args.userEmail] as unknown as never[],
  )) as unknown as Array<{ event_data: unknown }>;
  const row = rows[0];
  if (!row) return null;
  let data: Record<string, unknown>;
  try {
    data = parseEventData(row.event_data);
  } catch {
    return null;
  }
  const venueName = typeof data.venue_name === "string" ? data.venue_name.trim() : "";
  if (venueName.length === 0) return null;
  const rawCity = data.venue_city;
  const venueCity = typeof rawCity === "string" && rawCity.trim().length > 0
    ? rawCity.trim()
    : null;
  return { venueName, venueCity };
}

/**
 * Acquire `SELECT ... FOR UPDATE` on `poster_drafts` + read all draft
 * media rows under the same lock. Must run inside an open transaction
 * on `conn`. Lock held until the surrounding `sql.begin` commits or
 * rolls back.
 */
export async function selectDraftForUpdate(
  conn: TransactionSql,
  args: { draftId: string; userEmail: string },
): Promise<LockedDraft> {
  const draftRows = (await conn.unsafe(
    `
      SELECT id, user_email, event_data
      FROM poster_drafts
      WHERE id = $1
        AND LOWER(TRIM(user_email)) = LOWER(TRIM($2))
      FOR UPDATE
    `,
    [args.draftId, args.userEmail] as unknown as never[],
  )) as unknown as DraftRow[];

  const row = draftRows[0];
  if (!row) throw new DraftNotFoundError(args.draftId);

  const mediaRows = (await conn.unsafe(
    `
      SELECT id, draft_id, media_type, storage_path, preview_path,
             sort_order, is_primary
      FROM poster_draft_media
      WHERE draft_id = $1
      ORDER BY is_primary DESC, sort_order ASC, created_at ASC
    `,
    [args.draftId] as unknown as never[],
  )) as unknown as DraftMediaRow[];

  if (mediaRows.length === 0) {
    throw new MissingDraftMediaError(
      `Draft ${args.draftId} has no media attached — upload a poster via \`POST /api/drafts/${args.draftId}/media\` (or use \`localpulse publish event.json poster.jpg\` end-to-end) before publishing.`,
    );
  }

  const primary = mediaRows.find((m) => m.is_primary === true) ?? mediaRows[0];
  if (!primary || !primary.storage_path) {
    throw new MissingDraftMediaError(
      `Draft ${args.draftId} primary media row exists but has no \`storage_path\` — the upload was interrupted; re-upload the poster via \`POST /api/drafts/${args.draftId}/media\`.`,
    );
  }

  return {
    draft_id: row.id,
    user_email: row.user_email,
    event_data: parseEventData(row.event_data),
    primary_media_path: primary.storage_path,
    primary_media_type: primary.media_type ?? "image",
    media_rows: mediaRows,
  };
}

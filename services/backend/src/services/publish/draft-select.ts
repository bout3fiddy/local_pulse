/**
 * `SELECT ... FOR UPDATE` helpers — port of
 * `publish_service.py::_load_locked_draft`.
 *
 * The row lock is what makes publish atomic w.r.t. concurrent edits +
 * concurrent publishes of the same draft. Callers must pass a
 * `TransactionSql` obtained from the enclosing `sql.begin(...)` block.
 */

import type { TransactionSql } from "postgres";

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
    throw new InvalidEventDataError("Draft has no event_data");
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
      throw new InvalidEventDataError("Draft event_data is not valid JSON", {
        error: err instanceof Error ? err.message : String(err),
      });
    }
  }
  throw new InvalidEventDataError("Draft has no event_data");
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
        AND user_email = $2
      FOR UPDATE
    `,
    [args.draftId, args.userEmail] as unknown as never[],
  )) as unknown as DraftRow[];

  const row = draftRows[0];
  if (!row) throw new DraftNotFoundError();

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

  if (mediaRows.length === 0) throw new MissingDraftMediaError();

  const primary = mediaRows.find((m) => m.is_primary === true) ?? mediaRows[0];
  if (!primary || !primary.storage_path) {
    throw new MissingDraftMediaError("Primary draft media has no storage_path");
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

/**
 * Raw SQL for `/api/drafts/{id}/media` — list, counts, insert, sync, delete.
 *
 * Split from `db/queries/drafts.ts` to stay under the per-module LOC
 * budget. CRUD helpers live there; anything that touches
 * `poster_draft_media` lives here.
 */

import type { Sql, TransactionSql } from "postgres";

import type { DraftMediaRowRaw } from "../../services/drafts/serializer";

type Conn = Sql | TransactionSql;

export async function checkDraftOwnership(
  sql: Conn,
  draftId: string,
  userEmail: string,
): Promise<boolean> {
  const rows = (await sql.unsafe(
    `
      SELECT 1 AS ok
      FROM poster_drafts
      WHERE id = $1
        AND LOWER(TRIM(user_email)) = LOWER(TRIM($2))
      LIMIT 1
    `,
    [draftId, userEmail] as unknown as never[],
  )) as unknown as { ok: number }[];
  return rows.length > 0;
}

export async function listDraftMedia(
  sql: Conn,
  draftId: string,
  userEmail: string,
  limit: number,
): Promise<DraftMediaRowRaw[]> {
  const rows = (await sql.unsafe(
    `
      SELECT m.id, m.draft_id, m.media_type, m.storage_path, m.preview_path,
             m.sort_order, m.is_primary
      FROM poster_draft_media m
      JOIN poster_drafts d ON d.id = m.draft_id
      WHERE m.draft_id = $1
        AND LOWER(TRIM(d.user_email)) = LOWER(TRIM($2))
      ORDER BY m.sort_order ASC, m.created_at ASC
      LIMIT $3
    `,
    [draftId, userEmail, limit] as unknown as never[],
  )) as unknown as DraftMediaRowRaw[];
  return rows;
}

export interface DraftMediaCounts {
  readonly total: number;
  readonly videos: number;
}

export async function fetchDraftMediaCounts(
  sql: Conn,
  draftId: string,
): Promise<DraftMediaCounts> {
  const rows = (await sql.unsafe(
    `
      SELECT COUNT(*)::int AS total,
             COUNT(*) FILTER (WHERE media_type = 'video')::int AS videos
      FROM poster_draft_media
      WHERE draft_id = $1
    `,
    [draftId] as unknown as never[],
  )) as unknown as { total: number; videos: number }[];
  const row = rows[0];
  return {
    total: row ? Number(row.total ?? 0) : 0,
    videos: row ? Number(row.videos ?? 0) : 0,
  };
}

export async function clearDraftPrimaryMedia(
  sql: Conn,
  draftId: string,
): Promise<void> {
  await sql.unsafe(
    `
      UPDATE poster_draft_media
      SET is_primary = FALSE,
          updated_at = NOW()
      WHERE draft_id = $1
    `,
    [draftId] as unknown as never[],
  );
}

export async function lockDraftOwnerForUpdate(
  sql: Conn,
  draftId: string,
  userEmail: string,
): Promise<boolean> {
  const rows = (await sql.unsafe(
    `
      SELECT 1 AS ok
      FROM poster_drafts
      WHERE id = $1
        AND LOWER(TRIM(user_email)) = LOWER(TRIM($2))
      FOR UPDATE
    `,
    [draftId, userEmail] as unknown as never[],
  )) as unknown as { ok: number }[];
  return rows.length > 0;
}

export interface InsertDraftMediaInput {
  readonly draftId: string;
  readonly mediaType: "image" | "video";
  readonly storagePath: string;
  readonly previewPath: string | null;
  readonly sortOrder: number;
  readonly isPrimary: boolean;
}

export async function insertDraftMedia(
  sql: Conn,
  input: InsertDraftMediaInput,
): Promise<DraftMediaRowRaw | null> {
  const rows = (await sql.unsafe(
    `
      INSERT INTO poster_draft_media (
          draft_id,
          media_type,
          storage_path,
          preview_path,
          sort_order,
          is_primary
      ) VALUES ($1, $2, $3, $4, $5, $6)
      RETURNING id, draft_id, media_type, storage_path, preview_path,
                sort_order, is_primary
    `,
    [
      input.draftId,
      input.mediaType,
      input.storagePath,
      input.previewPath,
      input.sortOrder,
      input.isPrimary,
    ] as unknown as never[],
  )) as unknown as DraftMediaRowRaw[];
  return rows[0] ?? null;
}

export async function listDraftMediaIdsForSync(
  sql: Conn,
  draftId: string,
  userEmail: string,
  limit: number,
): Promise<string[]> {
  const rows = (await sql.unsafe(
    `
      SELECT m.id
      FROM poster_draft_media m
      JOIN poster_drafts d ON d.id = m.draft_id
      WHERE m.draft_id = $1
        AND LOWER(TRIM(d.user_email)) = LOWER(TRIM($2))
      ORDER BY m.created_at ASC
      LIMIT $3
    `,
    [draftId, userEmail, limit] as unknown as never[],
  )) as unknown as { id: string }[];
  return rows.map((r) => String(r.id));
}

export interface DraftMediaSyncUpdate {
  readonly mediaId: string;
  readonly draftId: string;
  readonly sortOrder: number;
  readonly isPrimary: boolean;
}

export async function applyDraftMediaSync(
  sql: Conn,
  item: DraftMediaSyncUpdate,
): Promise<void> {
  await sql.unsafe(
    `
      UPDATE poster_draft_media
      SET sort_order = $1,
          is_primary = $2,
          updated_at = NOW()
      WHERE id = $3
        AND draft_id = $4
    `,
    [
      item.sortOrder,
      item.isPrimary,
      item.mediaId,
      item.draftId,
    ] as unknown as never[],
  );
}

export async function deleteDraftMediaRow(
  sql: Conn,
  mediaId: string,
  draftId: string,
  userEmail: string,
): Promise<{
  storage_path: string | null;
  preview_path: string | null;
  media_type: string | null;
} | null> {
  const rows = (await sql.unsafe(
    `
      DELETE FROM poster_draft_media
      WHERE id = $1
        AND draft_id = $2
        AND EXISTS (
          SELECT 1 FROM poster_drafts d
          WHERE d.id = poster_draft_media.draft_id
            AND LOWER(TRIM(d.user_email)) = LOWER(TRIM($3))
        )
      RETURNING storage_path, preview_path, media_type
    `,
    [mediaId, draftId, userEmail] as unknown as never[],
  )) as unknown as {
    storage_path: string | null;
    preview_path: string | null;
    media_type: string | null;
  }[];
  return rows[0] ?? null;
}

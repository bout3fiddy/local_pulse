/**
 * SQL for the edit surface. Query strings are kept stable to preserve
 * query plans.
 */

import type { Sql, TransactionSql } from "postgres";

import {
  POSTER_MEDIA_INSERT_COLUMNS,
  POSTER_MEDIA_SELECT_COLUMNS,
  posterMediaSelectColumnsSql,
} from "../../shared/poster-media-columns";

/** Accepts either the top-level pool or an in-flight transaction. */
export type SqlExecutor = Sql | TransactionSql;

// ---------------------------------------------------------------------------
// /api/my-posters
// ---------------------------------------------------------------------------

export const USER_POSTERS_LIMIT = 50;

export interface UserPosterRow {
  readonly poster_id: string;
  readonly file_path: string | null;
  readonly status: string;
  readonly published: boolean | null;
  readonly created_at: Date | string | null;
  readonly search_blob: unknown;
}

export async function fetchUserPosters(
  sql: SqlExecutor,
  userEmail: string,
  statuses: readonly string[],
  limit: number = USER_POSTERS_LIMIT,
): Promise<UserPosterRow[]> {
  const rows = await sql.unsafe(
    `
      SELECT
          p.poster_id,
          p.file_path,
          p.status,
          p.published,
          p.created_at,
          p.search_blob
      FROM posters p
      WHERE p.uploaded_by = $1
          AND p.status = ANY($2)
          AND p.search_blob IS NOT NULL
          AND p.published = TRUE
      ORDER BY p.created_at DESC
      LIMIT $3
    `,
    [userEmail, statuses as unknown as string[], limit],
  );
  return rows as unknown as UserPosterRow[];
}

// ---------------------------------------------------------------------------
// /api/poster/{id}/status
// ---------------------------------------------------------------------------

export interface PosterStatusRow {
  readonly poster_id: string;
  readonly status: string;
  readonly uploaded_by: string | null;
  readonly failed_reason: string | null;
  readonly published: boolean | null;
  readonly title: string | null;
  readonly is_safe: boolean | null;
  readonly rejection_reason: string | null;
}

export async function fetchPosterStatus(
  sql: SqlExecutor,
  posterId: string,
): Promise<PosterStatusRow | null> {
  const rows = await sql.unsafe(
    `
      SELECT
          p.poster_id,
          p.status,
          p.uploaded_by,
          p.failed_reason,
          p.published,
          e.title,
          e.is_safe,
          e.rejection_reason
      FROM posters p
      LEFT JOIN events e ON p.poster_id = e.poster_id
      WHERE p.poster_id = $1
      LIMIT 1
    `,
    [posterId],
  );
  const list = rows as unknown as PosterStatusRow[];
  return list[0] ?? null;
}

// ---------------------------------------------------------------------------
// DELETE /api/poster/{id} — transactional fan-out
// ---------------------------------------------------------------------------

/**
 * Delete children (event_likes, poster_media, events) before the poster
 * row itself. Returns true iff the poster row was deleted. Mirrors
 * `PosterRepository.delete_poster`.
 */
export async function deletePosterAndChildren(
  sql: Sql,
  posterId: string,
): Promise<boolean> {
  let deleted = false;
  await sql.begin(async (tx) => {
    await tx.unsafe(`DELETE FROM event_likes WHERE poster_id = $1`, [posterId]);
    await tx.unsafe(`DELETE FROM poster_media WHERE poster_id = $1`, [posterId]);
    await tx.unsafe(`DELETE FROM events WHERE poster_id = $1`, [posterId]);
    const rows = (await tx.unsafe(
      `DELETE FROM posters WHERE poster_id = $1 RETURNING poster_id`,
      [posterId],
    )) as unknown as { poster_id: string }[];
    deleted = rows.length > 0;
  });
  return deleted;
}

export async function fetchPosterMediaPaths(
  sql: SqlExecutor,
  posterId: string,
): Promise<readonly { storage_path: string | null; preview_path: string | null }[]> {
  const rows = await sql.unsafe(
    `
      SELECT storage_path, preview_path
      FROM poster_media
      WHERE poster_id = $1
    `,
    [posterId],
  );
  return rows as unknown as {
    storage_path: string | null;
    preview_path: string | null;
  }[];
}

// ---------------------------------------------------------------------------
// Poster media CRUD
// ---------------------------------------------------------------------------

export async function fetchPosterMediaCounts(
  sql: SqlExecutor,
  posterId: string,
): Promise<{ total: number; videos: number }> {
  const rows = await sql.unsafe(
    `
      SELECT COUNT(*) AS total,
             COUNT(*) FILTER (WHERE media_type = 'video') AS videos
      FROM poster_media
      WHERE poster_id = $1
    `,
    [posterId],
  );
  const row = (rows as unknown as { total: number | string; videos: number | string }[])[0];
  return {
    total: Number(row?.total ?? 0) || 0,
    videos: Number(row?.videos ?? 0) || 0,
  };
}

export async function clearPrimaryMedia(sql: SqlExecutor, posterId: string): Promise<void> {
  await sql.unsafe(
    `UPDATE poster_media SET is_primary = FALSE WHERE poster_id = $1`,
    [posterId],
  );
}

export async function insertPosterMedia(
  sql: SqlExecutor,
  args: {
    posterId: string;
    mediaType: string;
    storagePath: string;
    sortOrder: number;
    isPrimary: boolean;
  },
): Promise<PosterMediaRowOut | null> {
  const rows = await sql.unsafe(
    `
      INSERT INTO poster_media (
          poster_id, media_type, storage_path, sort_order, is_primary
      ) VALUES ($1, $2, $3, $4, $5)
      RETURNING ${posterMediaSelectColumnsSql()}
    `,
    [args.posterId, args.mediaType, args.storagePath, args.sortOrder, args.isPrimary],
  );
  const list = rows as unknown as PosterMediaRowOut[];
  return list[0] ?? null;
}

export async function lockAndFetchMediaForReplace(
  sql: SqlExecutor,
  mediaId: string,
  posterId: string,
): Promise<{ media_type: string; storage_path: string | null; preview_path: string | null } | null> {
  const rows = await sql.unsafe(
    `
      SELECT media_type, storage_path, preview_path
      FROM poster_media
      WHERE id = $1 AND poster_id = $2
      FOR UPDATE
    `,
    [mediaId, posterId],
  );
  const list = rows as unknown as {
    media_type: string;
    storage_path: string | null;
    preview_path: string | null;
  }[];
  return list[0] ?? null;
}

export async function updateMediaRow(
  sql: SqlExecutor,
  args: {
    mediaId: string;
    posterId: string;
    mediaType: string;
    storagePath: string;
    sortOrder: number;
    isPrimary: boolean;
  },
): Promise<PosterMediaRowOut | null> {
  const rows = await sql.unsafe(
    `
      UPDATE poster_media
      SET media_type = $1,
          storage_path = $2,
          preview_path = NULL,
          width = NULL,
          height = NULL,
          duration_seconds = NULL,
          sort_order = $3,
          is_primary = $4
      WHERE id = $5 AND poster_id = $6
      RETURNING ${posterMediaSelectColumnsSql()}
    `,
    [
      args.mediaType,
      args.storagePath,
      args.sortOrder,
      args.isPrimary,
      args.mediaId,
      args.posterId,
    ],
  );
  const list = rows as unknown as PosterMediaRowOut[];
  return list[0] ?? null;
}

export async function deleteMediaRow(
  sql: SqlExecutor,
  mediaId: string,
  posterId: string,
): Promise<{ storage_path: string | null; preview_path: string | null } | null> {
  const rows = await sql.unsafe(
    `
      DELETE FROM poster_media
      WHERE id = $1 AND poster_id = $2
      RETURNING storage_path, preview_path
    `,
    [mediaId, posterId],
  );
  const list = rows as unknown as {
    storage_path: string | null;
    preview_path: string | null;
  }[];
  return list[0] ?? null;
}

export async function lockPosterMediaForSync(
  sql: SqlExecutor,
  posterId: string,
): Promise<readonly { id: string }[]> {
  const rows = await sql.unsafe(
    `SELECT id FROM poster_media WHERE poster_id = $1 FOR UPDATE`,
    [posterId],
  );
  return rows as unknown as { id: string }[];
}

export async function applyMediaSyncUpdate(
  sql: SqlExecutor,
  args: { mediaId: string; posterId: string; sortOrder: number; isPrimary: boolean },
): Promise<void> {
  await sql.unsafe(
    `
      UPDATE poster_media
      SET sort_order = $1, is_primary = $2
      WHERE id = $3 AND poster_id = $4
    `,
    [args.sortOrder, args.isPrimary, args.mediaId, args.posterId],
  );
}

export async function advisoryLock(sql: SqlExecutor, key: string): Promise<void> {
  await sql.unsafe(`SELECT pg_advisory_xact_lock(hashtext($1))`, [key]);
}

export type PosterMediaRowOut = {
  id: string;
  poster_id: string;
  media_type: string;
  storage_path: string | null;
  preview_path: string | null;
  sort_order: number;
  is_primary: boolean;
  width: number | null;
  height: number | null;
  duration_seconds: number | null;
};

// ---------------------------------------------------------------------------
// Entity CRUD
// ---------------------------------------------------------------------------

export const ENTITY_PATCHABLE_COLS = [
  "name",
  "entity_type",
  "description",
  "event_role",
  "links",
] as const;
export type EntityPatchableCol = (typeof ENTITY_PATCHABLE_COLS)[number];

export async function fetchNextEntitySortOrder(
  sql: SqlExecutor,
  posterId: string,
): Promise<number> {
  const rows = await sql.unsafe(
    `SELECT COALESCE(MAX(sort_order) + 1, 0) AS next_order FROM entities WHERE poster_id = $1`,
    [posterId],
  );
  const list = rows as unknown as { next_order: number | string }[];
  return Number(list[0]?.next_order ?? 0) || 0;
}

export async function upsertEntity(
  sql: SqlExecutor,
  args: {
    posterId: string;
    name: string;
    entity_type: string;
    description: string | null;
    event_role: string | null;
    linksJson: string;
    sortOrder: number;
    /** Opt-in: also overwrite `sort_order` on conflict. Bulk-replace sets
     *  this so reordering the requested list reorders the DB rows; POST
     *  omits it so re-adding an existing entity doesn't silently move it
     *  to the end. */
    updateSortOrder?: boolean;
    /** Opt-in: also overwrite `name` on conflict so the requested display
     *  casing wins. Natural key is `LOWER(TRIM(name))`, so casing drift
     *  ("iguana death cult" vs "Iguana Death Cult") otherwise keeps the
     *  originally-inserted casing indefinitely. POST omits this so a
     *  careless re-add can't rewrite a hand-curated name. */
    updateName?: boolean;
  },
): Promise<number | null> {
  const sortOrderUpdate = args.updateSortOrder
    ? "sort_order = EXCLUDED.sort_order,\n          "
    : "";
  const nameUpdate = args.updateName ? "name = EXCLUDED.name,\n          " : "";
  const rows = await sql.unsafe(
    `
      INSERT INTO entities (poster_id, name, entity_type, description,
          event_role, links, sort_order)
      VALUES ($1, $2, $3, $4, $5, $6::jsonb, $7)
      ON CONFLICT (poster_id, LOWER(TRIM(name)), entity_type) DO UPDATE
      SET ${nameUpdate}description = EXCLUDED.description,
          event_role = EXCLUDED.event_role,
          links = EXCLUDED.links,
          ${sortOrderUpdate}updated_at = now()
      RETURNING entity_id
    `,
    [
      args.posterId,
      args.name,
      args.entity_type,
      args.description,
      args.event_role,
      args.linksJson,
      args.sortOrder,
    ],
  );
  const list = rows as unknown as { entity_id: number | string }[];
  if (!list[0]) return null;
  const id = list[0].entity_id;
  return typeof id === "number" ? id : Number(id);
}

export async function fetchEntityOwner(
  sql: SqlExecutor,
  entityId: number,
  posterId: string,
): Promise<string | null> {
  const rows = await sql.unsafe(
    `SELECT poster_id FROM entities WHERE entity_id = $1 AND poster_id = $2`,
    [entityId, posterId],
  );
  const list = rows as unknown as { poster_id: string | null }[];
  return list[0]?.poster_id ?? null;
}

export async function deleteEntity(
  sql: SqlExecutor,
  entityId: number,
  posterId: string,
): Promise<boolean> {
  const rows = await sql.unsafe(
    `DELETE FROM entities WHERE entity_id = $1 AND poster_id = $2 RETURNING entity_id`,
    [entityId, posterId],
  );
  return (rows as unknown as unknown[]).length > 0;
}

export async function fetchEntitiesOrdered(
  sql: SqlExecutor,
  posterId: string,
): Promise<readonly { entity_id: number; name: string; entity_type: string }[]> {
  const rows = await sql.unsafe(
    `SELECT entity_id, name, entity_type FROM entities WHERE poster_id = $1 ORDER BY sort_order`,
    [posterId],
  );
  return (rows as unknown as { entity_id: number | string; name: string; entity_type: string }[]).map(
    (r) => ({
      entity_id: typeof r.entity_id === "number" ? r.entity_id : Number(r.entity_id),
      name: r.name,
      entity_type: r.entity_type,
    }),
  );
}

/** Batch-delete entity rows by id, scoped to a single poster. */
export async function deleteEntitiesByIds(
  sql: SqlExecutor,
  entityIds: readonly number[],
  posterId: string,
): Promise<void> {
  if (entityIds.length === 0) return;
  await sql.unsafe(
    `DELETE FROM entities WHERE poster_id = $1 AND entity_id = ANY($2::int[])`,
    [posterId, entityIds as unknown as number[]],
  );
}

export async function fetchEventPerformers(
  sql: SqlExecutor,
  posterId: string,
): Promise<readonly string[]> {
  const rows = await sql.unsafe(
    `SELECT performers FROM events WHERE poster_id = $1`,
    [posterId],
  );
  const row = (rows as unknown as { performers: string[] | null }[])[0];
  return row?.performers ?? [];
}

export async function fetchSearchBlob(
  sql: SqlExecutor,
  posterId: string,
): Promise<unknown> {
  const rows = await sql.unsafe(
    `SELECT search_blob FROM posters WHERE poster_id = $1`,
    [posterId],
  );
  const row = (rows as unknown as { search_blob: unknown }[])[0];
  return row?.search_blob ?? null;
}

export async function replaceSearchBlob(
  sql: SqlExecutor,
  posterId: string,
  blob: Record<string, unknown>,
): Promise<void> {
  // `postgres.js` encodes JS objects as jsonb natively; do NOT pass a
  // pre-stringified JSON here — the driver JSON-encodes the string again,
  // storing a jsonb scalar string instead of the object and breaking every
  // `search_blob->>` lookup downstream.
  await sql.unsafe(
    `UPDATE posters SET search_blob = $1 WHERE poster_id = $2`,
    [blob, posterId] as unknown as never[],
  );
}

export async function updateEntityColumns(
  sql: SqlExecutor,
  args: {
    entityId: number;
    posterId: string;
    sets: readonly string[];
    params: readonly unknown[];
  },
): Promise<void> {
  const allParams = [...args.params, args.entityId, args.posterId];
  await sql.unsafe(
    `
      UPDATE entities
      SET ${args.sets.join(", ")}
      WHERE entity_id = $${allParams.length - 1} AND poster_id = $${allParams.length}
    `,
    allParams as unknown as never[],
  );
}

export { POSTER_MEDIA_INSERT_COLUMNS, POSTER_MEDIA_SELECT_COLUMNS };

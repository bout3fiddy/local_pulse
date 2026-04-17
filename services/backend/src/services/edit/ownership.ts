/**
 * Poster ownership service. Mirrors `verify_poster_ownership` +
 * `get_poster_metadata` from the Python side with byte-equal SQL.
 *
 * The ownership check is email-based: the owner recorded on the poster
 * row (`uploaded_by`) is compared case-insensitively to the caller.
 */

import type { SqlExecutor } from "../../db/queries/edit";

export const POSTER_LOOKUP_LIMIT = 1;

export const PUBLISHED_POSTER_STATUSES = ["compiled"] as const;
export const PUBLISHABLE_STATUSES = ["enriched", "compiled"] as const;
export const OWNERSHIP_ERROR_MESSAGE =
  "You do not have permission to edit this poster";

export interface PosterMetadataRow {
  readonly poster_id: string;
  readonly uploaded_by: string | null;
  readonly status: string | null;
  readonly published: boolean | null;
  readonly file_path: string | null;
  readonly search_blob: unknown;
}

/**
 * Load poster metadata — minimal row needed for ownership + delete.
 * Mirrors `PosterRepository.fetch_metadata`.
 */
export async function fetchPosterMetadata(
  sql: SqlExecutor,
  posterId: string,
): Promise<PosterMetadataRow | null> {
  const rows = await sql.unsafe(
    `
      SELECT
          p.poster_id,
          p.uploaded_by,
          p.status,
          p.published,
          p.file_path,
          p.search_blob
      FROM posters p
      WHERE poster_id = $1
      LIMIT $2
    `,
    [posterId, POSTER_LOOKUP_LIMIT],
  );
  const list = rows as unknown as PosterMetadataRow[];
  return list[0] ?? null;
}

/**
 * Returns true when `userEmail` owns `posterId`. Comparison is
 * case-insensitive, with whitespace trimmed — mirrors Python.
 */
export async function verifyPosterOwnership(
  sql: SqlExecutor,
  posterId: string,
  userEmail: string,
): Promise<boolean> {
  const row = await fetchPosterMetadata(sql, posterId);
  if (!row) return false;
  const owner = row.uploaded_by ?? "";
  if (!owner) return false;
  return owner.trim().toLowerCase() === userEmail.trim().toLowerCase();
}

/**
 * Poster-media SQL. Port of
 * `src/local_pulse/public_runtime/repositories/poster_media_repository.py`.
 *
 * Uses the shared column-order contract from `poster-media-columns.ts`
 * so INSERT/SELECT stay byte-compatible across WPs.
 */

import type { Sql } from "postgres";

import { posterMediaSelectColumnsSql } from "../../shared/poster-media-columns";
import type { PosterMediaRow } from "../../services/events/poster-url";

export async function fetchMediaForPoster(
  sql: Sql,
  posterId: string,
  limit: number,
): Promise<PosterMediaRow[]> {
  const rows = await sql.unsafe(
    `
    SELECT
        ${posterMediaSelectColumnsSql()}
    FROM poster_media
    WHERE poster_id = $1
    ORDER BY sort_order ASC, created_at ASC
    LIMIT $2
  `,
    [posterId, limit],
  );
  return rows as unknown as PosterMediaRow[];
}

export async function fetchMediaForPosters(
  sql: Sql,
  posterIds: readonly string[],
  limitPerPoster: number,
): Promise<PosterMediaRow[]> {
  if (posterIds.length === 0) return [];
  const rows = await sql.unsafe(
    `
    SELECT
        ${posterMediaSelectColumnsSql("ranked")}
    FROM (
        SELECT
            m.*,
            row_number() OVER (
                PARTITION BY m.poster_id
                ORDER BY m.sort_order ASC, m.created_at ASC
            ) AS rn
        FROM poster_media m
        WHERE m.poster_id = ANY($1::uuid[])
    ) ranked
    WHERE rn <= $2
    ORDER BY ranked.poster_id, ranked.sort_order ASC, ranked.created_at ASC
  `,
    [posterIds as unknown as string[], limitPerPoster],
  );
  return rows as unknown as PosterMediaRow[];
}

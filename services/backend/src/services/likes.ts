/**
 * Poster-like use cases. Folds
 * `public_runtime/services/like_service.py` +
 * `public_runtime/repositories/like_repository.py` into a flat module. SQL
 * lives in `db/queries/likes.ts`.
 */

import type { LikeStatus, LikeBatchItem } from "@localpulse/api-contracts";

import type { PostgresClient } from "../db/pool";
import {
  fetchLikeCount,
  fetchLikeCounts,
  fetchLikeRow,
  fetchUserLikeIds,
  toggleLikeRow,
} from "../db/queries/likes";

/** Mirrors `public_runtime.constants.MAX_LIKE_STATUS_BATCH` (cap inside service). */
export const MAX_LIKE_STATUS_BATCH = 50;

/** Whether *user* has liked *poster*, plus the current total count. */
export async function getLikeStatus(
  sql: PostgresClient,
  userId: string | null,
  posterId: string,
): Promise<LikeStatus> {
  const count = await fetchLikeCount(sql, posterId);
  if (!userId) {
    return { liked: false, count };
  }
  const row = await fetchLikeRow(sql, userId, posterId);
  return { liked: row !== null, count };
}

/**
 * Toggle *user*'s like on *poster* atomically, then read the fresh count.
 * Returns the new status. Idempotent against concurrent double-POSTs —
 * the SQL CTE guarantees exactly one row change per call.
 */
export async function toggleLike(
  sql: PostgresClient,
  userId: string,
  posterId: string,
): Promise<LikeStatus> {
  const liked = await toggleLikeRow(sql, userId, posterId);
  const count = await fetchLikeCount(sql, posterId);
  return { liked, count };
}

/**
 * Fetch per-poster like state + counts for *posterIds*. Deduplicates and
 * caps to MAX_LIKE_STATUS_BATCH to match Python. Returns items in the
 * order of the deduped input.
 */
export async function getLikeStatusBatch(
  sql: PostgresClient,
  userId: string | null,
  posterIds: readonly string[],
): Promise<LikeBatchItem[]> {
  if (posterIds.length === 0) return [];

  const unique: string[] = [];
  const seen = new Set<string>();
  for (const id of posterIds) {
    if (seen.has(id)) continue;
    seen.add(id);
    unique.push(id);
    if (unique.length >= MAX_LIKE_STATUS_BATCH) break;
  }

  const counts = await fetchLikeCounts(sql, unique);
  const likedIds = userId ? await fetchUserLikeIds(sql, userId, unique) : new Set<string>();

  return unique.map((posterId) => ({
    poster_id: posterId,
    liked: likedIds.has(posterId),
    count: counts.get(posterId) ?? 0,
  }));
}

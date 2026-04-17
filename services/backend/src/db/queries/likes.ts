/**
 * Raw SQL for the event-likes domain. Mirrors
 * `src/local_pulse/public_runtime/repositories/like_repository.py`.
 *
 * These are `postgres.js` tagged-template invocations wrapped in small
 * functions so the service layer stays decoupled from SQL syntax. All
 * queries accept an `Sql` handle; the caller is responsible for resolving
 * one from the pool (or supplying a test double).
 */

import type { PostgresClient } from "../pool";

export interface LikeRow {
  readonly user_id: string;
  readonly poster_id: string;
}

export interface LikeCountRow {
  readonly poster_id: string;
  readonly count: number;
}

export async function fetchLikeRow(
  sql: PostgresClient,
  userId: string,
  posterId: string,
): Promise<LikeRow | null> {
  const rows = await sql<LikeRow[]>`
    SELECT user_id, poster_id
    FROM event_likes
    WHERE user_id = ${userId} AND poster_id = ${posterId}
    LIMIT 1
  `;
  return rows[0] ?? null;
}

/**
 * Atomic toggle: delete if present else insert. Returns the resulting
 * `liked` boolean.
 */
export async function toggleLikeRow(
  sql: PostgresClient,
  userId: string,
  posterId: string,
): Promise<boolean> {
  const rows = await sql<{ liked: boolean }[]>`
    WITH deleted AS (
      DELETE FROM event_likes
      WHERE user_id = ${userId} AND poster_id = ${posterId}
      RETURNING user_id
    ),
    inserted AS (
      INSERT INTO event_likes (user_id, poster_id)
      SELECT ${userId}, ${posterId}
      WHERE NOT EXISTS (SELECT 1 FROM deleted)
      RETURNING user_id
    )
    SELECT (EXISTS (SELECT 1 FROM inserted)) AS liked
  `;
  const first = rows[0];
  return Boolean(first?.liked);
}

export async function fetchLikeCount(
  sql: PostgresClient,
  posterId: string,
): Promise<number> {
  const rows = await sql<{ count: string | number }[]>`
    SELECT COUNT(*)::bigint AS count
    FROM event_likes
    WHERE poster_id = ${posterId}
  `;
  const raw = rows[0]?.count ?? 0;
  return typeof raw === "string" ? Number.parseInt(raw, 10) : raw;
}

export async function fetchLikeCounts(
  sql: PostgresClient,
  posterIds: readonly string[],
): Promise<Map<string, number>> {
  if (posterIds.length === 0) return new Map();
  const rows = await sql<{ poster_id: string; count: string | number }[]>`
    SELECT poster_id, COUNT(*)::bigint AS count
    FROM event_likes
    WHERE poster_id = ANY(${sql.array(posterIds as string[])}::uuid[])
    GROUP BY poster_id
  `;
  const out = new Map<string, number>();
  for (const row of rows) {
    const n =
      typeof row.count === "string"
        ? Number.parseInt(row.count, 10)
        : row.count;
    out.set(row.poster_id, n);
  }
  return out;
}

export async function fetchUserLikeIds(
  sql: PostgresClient,
  userId: string,
  posterIds: readonly string[],
): Promise<Set<string>> {
  if (posterIds.length === 0) return new Set();
  const rows = await sql<{ poster_id: string }[]>`
    SELECT poster_id
    FROM event_likes
    WHERE user_id = ${userId}
      AND poster_id = ANY(${sql.array(posterIds as string[])}::uuid[])
  `;
  const out = new Set<string>();
  for (const row of rows) out.add(row.poster_id);
  return out;
}

/**
 * Poster ownership service.
 *
 * The ownership check is email-based: the owner recorded on the poster
 * row (`uploaded_by`) is compared case-insensitively to the caller.
 *
 * All email comparisons in the repo must go through either:
 *   - `normalizeEmail` (in-memory compare) or
 *   - `requireOwnership` (DB compare via `LOWER(...) = LOWER($N)`).
 *
 * Raw `user_email = $N` / `uploaded_by = $N` SQL comparisons contradict
 * the `lower_email_indexes` migration; keep them normalized.
 */

import type { SqlExecutor } from "../../db/queries/edit";

export const POSTER_LOOKUP_LIMIT = 1;

export const PUBLISHED_POSTER_STATUSES = ["compiled"] as const;
/**
 * Single source of truth for "which statuses can the poster's owner
 * operate on?" PATCH and DELETE both gate on this tuple — drift here
 * was the 409 "not published yet" bug on `enriched` rows.
 */
export const PUBLISHABLE_STATUSES = ["enriched", "compiled"] as const;
export type PublishableStatus = (typeof PUBLISHABLE_STATUSES)[number];

export function isPublishableStatus(
  status: string | null | undefined,
): status is PublishableStatus {
  if (!status) return false;
  return (PUBLISHABLE_STATUSES as readonly string[]).includes(status);
}

export const OWNERSHIP_ERROR_MESSAGE =
  "You do not have permission to edit this poster";

/**
 * Normalize an email string for comparison: trim surrounding whitespace
 * and lowercase. Must be applied to BOTH sides of every comparison.
 * Callers that pass this to SQL params still get a case-insensitive
 * match because ownership queries wrap both sides in `LOWER(...)`.
 */
export function normalizeEmail(email: string | null | undefined): string {
  return (email ?? "").trim().toLowerCase();
}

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
 * case-insensitive, with whitespace trimmed.
 */
export async function verifyPosterOwnership(
  sql: SqlExecutor,
  posterId: string,
  userEmail: string,
): Promise<boolean> {
  const row = await fetchPosterMetadata(sql, posterId);
  if (!row) return false;
  return ownsByEmail(row.uploaded_by, userEmail);
}

/**
 * Generic owner-column comparator: true when both sides, normalized,
 * are the same non-empty string. Used by the `/status` endpoint and the
 * delete/PATCH gates so every call site shares one rule.
 */
export function ownsByEmail(
  storedEmail: string | null | undefined,
  callerEmail: string | null | undefined,
): boolean {
  const owner = normalizeEmail(storedEmail);
  if (!owner) return false;
  return owner === normalizeEmail(callerEmail);
}

/**
 * Supported ownership tables. The helper builds the right
 * owner-column + id-column SQL for each. Add a new branch here rather
 * than hand-rolling a LOWER(...) query in a route.
 */
export type OwnedTable = "posters" | "poster_drafts";

interface OwnershipTableSpec {
  readonly table: string;
  readonly idColumn: string;
  readonly emailColumn: string;
}

const OWNERSHIP_TABLES: Readonly<Record<OwnedTable, OwnershipTableSpec>> = {
  posters: {
    table: "posters",
    idColumn: "poster_id",
    emailColumn: "uploaded_by",
  },
  poster_drafts: {
    table: "poster_drafts",
    idColumn: "id",
    emailColumn: "user_email",
  },
};

/**
 * Case-insensitive ownership check against a DB row. Returns `true`
 * when the row exists and its email column matches `userEmail` under
 * `LOWER(TRIM(...))` normalization. Callers should translate `false` to
 * a 403 response (or 404 if they want to hide row existence).
 */
export async function requireOwnership(
  sql: SqlExecutor,
  args: {
    readonly table: OwnedTable;
    readonly id: string;
    readonly userEmail: string;
  },
): Promise<boolean> {
  const spec = OWNERSHIP_TABLES[args.table];
  const rows = await sql.unsafe(
    `
      SELECT 1 AS ok
      FROM ${spec.table}
      WHERE ${spec.idColumn} = $1
        AND LOWER(TRIM(${spec.emailColumn})) = LOWER(TRIM($2))
      LIMIT 1
    `,
    [args.id, args.userEmail],
  );
  return (rows as unknown as unknown[]).length > 0;
}

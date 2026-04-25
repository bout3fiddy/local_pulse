/**
 * Poster ownership service.
 *
 * Ownership is email-based. In-memory compares go through
 * `ownsByEmail` / `normalizeEmail`; SQL compares use
 * `LOWER(TRIM(col)) = LOWER(TRIM($N))` on both sides so mixed-case
 * historical rows still match. Matching functional indexes live in
 * `platform/database/postgres/migrations/20260421130000_add_lower_trim_owner_email_indexes.sql`.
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

/**
 * Cross-surface 403 message: surfaces in the UI as a toast AND in the
 * CLI as the failure-envelope `message`. Per WP-07 (2026-04-25, option b),
 * one rewritten string serves both: the UI toast continues to read
 * naturally; the CLI gets the recovery hint inline.
 */
export const OWNERSHIP_ERROR_MESSAGE =
  "This poster is owned by another account — only the original publisher (or an admin) can edit it. Run `localpulse auth status` to confirm which account is logged in.";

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

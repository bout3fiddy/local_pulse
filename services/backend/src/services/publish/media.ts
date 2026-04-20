/**
 * Draft → posters media re-parent path.
 *
 * Semantics:
 *   - Media rows are ordered `is_primary DESC, sort_order ASC,
 *     created_at ASC` at the SELECT layer (see `draft-select.ts`).
 *   - The drafts-bucket originals are server-side-copied into the
 *     posters bucket using the shared key. Copies run in parallel
 *     (`Promise.all` gather) so the draft row lock is not held across
 *     N sequential R2 round-trips.
 *   - Any copy failure aborts the publish: we log, then raise — the
 *     surrounding `sql.begin` rolls back, and the `publishDraft` wrapper
 *     cleans up any already-copied posters-bucket objects.
 *   - Copy is a no-op when buckets are missing / equal or when the
 *     storage backend does not expose `copyObject` (local dev without
 *     R2). In that case the INSERT still fires but `promotedKeys` stays
 *     empty — the draft-originals stay put; the cleanup helper is guarded
 *     the same way so we never delete the only copy.
 */

import type { TransactionSql } from "postgres";

import { derivativeKeysForStoragePath } from "../drafts/media-preview";
import { posterMediaInsertColumnsSql } from "../../shared/poster-media-columns";
import type { AsyncStorageClient } from "../../storage/async";
import type { DraftMediaRow, LockedDraft } from "./draft-select";

export interface MediaKeyGroups {
  /** Keys whose copy failure must abort publish (originals, preview). */
  readonly required: readonly string[];
  /**
   * Derived responsive-srcset derivatives — copied best-effort. A missing
   * derivative key in the drafts bucket (older drafts, encode failed at
   * upload) must not block publish; the frontend falls back to the
   * original src.
   */
  readonly optional: readonly string[];
}

/**
 * Group media-row keys by copy policy: required originals + preview vs
 * best-effort derivative objects.
 */
export function iterMediaKeys(
  rows: readonly DraftMediaRow[],
): MediaKeyGroups {
  const required: string[] = [];
  const optional: string[] = [];
  for (const row of rows) {
    if (row.storage_path) {
      required.push(row.storage_path);
      if ((row.media_type ?? "image") === "image") {
        optional.push(...derivativeKeysForStoragePath(row.storage_path));
      }
    }
    if (row.preview_path) required.push(row.preview_path);
  }
  return { required, optional };
}

export interface PromoteMediaArgs {
  readonly storage: AsyncStorageClient;
  readonly mediaRows: readonly DraftMediaRow[];
  readonly srcBucket: string | null;
  readonly dstBucket: string | null;
}

export interface PromoteMediaResult {
  /** Keys successfully copied to the destination bucket. */
  readonly promotedKeys: readonly string[];
  /** True when the copy step actually ran (useful to gate cleanup). */
  readonly didPromote: boolean;
}

/**
 * Server-side copy every draft-bucket key into the posters bucket under
 * the same key. Throws the first failure after attempting every key so
 * the caller knows which keys already landed.
 */
export async function promoteDraftMediaObjects(
  args: PromoteMediaArgs,
): Promise<PromoteMediaResult> {
  if (
    !args.srcBucket ||
    !args.dstBucket ||
    args.srcBucket === args.dstBucket
  ) {
    return { promotedKeys: [], didPromote: false };
  }
  const { required, optional } = iterMediaKeys(args.mediaRows);
  if (required.length === 0 && optional.length === 0) {
    return { promotedKeys: [], didPromote: false };
  }

  const promoted: string[] = [];

  // Required keys: copy failure aborts publish (caller rolls back).
  const requiredResults = await Promise.allSettled(
    required.map((key) =>
      args.storage.copyObject(args.srcBucket!, key, args.dstBucket!, key),
    ),
  );
  const failures: unknown[] = [];
  for (let i = 0; i < required.length; i++) {
    const r = requiredResults[i];
    const key = required[i];
    if (!r || key === undefined) continue;
    if (r.status === "fulfilled") promoted.push(key);
    else failures.push(r.reason);
  }

  if (failures.length > 0) {
    console.warn(
      `[publish] Failed to promote draft media objects from ${args.srcBucket} to ${args.dstBucket} (${failures.length} of ${required.length} required keys failed)`,
      failures[0],
    );
    const err = failures[0];
    if (err instanceof Error) throw err;
    throw new Error(String(err));
  }

  // Optional keys (derivatives): missing / failing sources are expected
  // for drafts predating derivative generation. Warn-skip on failure.
  if (optional.length > 0) {
    const optionalResults = await Promise.allSettled(
      optional.map((key) =>
        args.storage.copyObject(args.srcBucket!, key, args.dstBucket!, key),
      ),
    );
    for (let i = 0; i < optional.length; i++) {
      const r = optionalResults[i];
      const key = optional[i];
      if (!r || key === undefined) continue;
      if (r.status === "fulfilled") {
        promoted.push(key);
      } else {
        console.warn(
          `[publish] Skipped optional derivative ${args.srcBucket}/${key}:`,
          r.reason,
        );
      }
    }
  }

  return { promotedKeys: promoted, didPromote: true };
}

/**
 * Insert the draft's media rows into `poster_media` (keyed to the new
 * poster_id) via one `UNNEST` statement, then DELETE the originals from
 * `poster_draft_media`. One round-trip regardless of media count —
 * keeps the draft-row lock held for the minimum time.
 */
export async function reparentMediaRows(
  conn: TransactionSql,
  args: {
    draft: LockedDraft;
    posterId: string;
  },
): Promise<void> {
  const rows = args.draft.media_rows;
  if (rows.length > 0) {
    const types: string[] = [];
    const storagePaths: (string | null)[] = [];
    const previewPaths: (string | null)[] = [];
    const sortOrders: number[] = [];
    // postgres.js `conn.unsafe(..., [params])` mis-types a single-element
    // `boolean[]` as a scalar boolean, so send 0/1 and cast in-SQL.
    const isPrimary: number[] = [];
    const widths: (number | null)[] = [];
    const heights: (number | null)[] = [];
    const durations: (number | null)[] = [];
    for (const row of rows) {
      types.push(row.media_type ?? "image");
      storagePaths.push(row.storage_path ?? null);
      previewPaths.push(row.preview_path ?? null);
      sortOrders.push(Number.isFinite(row.sort_order) ? (row.sort_order as number) : 0);
      isPrimary.push(row.is_primary === true ? 1 : 0);
      widths.push(row.width ?? null);
      heights.push(row.height ?? null);
      durations.push(row.duration_seconds ?? null);
    }

    await conn.unsafe(
      `
        INSERT INTO poster_media (
          ${posterMediaInsertColumnsSql()}
        )
        SELECT $1,
               media_type,
               storage_path,
               preview_path,
               sort_order,
               is_primary::boolean,
               width,
               height,
               duration_seconds
        FROM UNNEST(
          $2::text[],
          $3::text[],
          $4::text[],
          $5::int[],
          $6::int[],
          $7::int[],
          $8::int[],
          $9::int[]
        ) AS t(media_type, storage_path, preview_path,
               sort_order, is_primary, width, height, duration_seconds)
      `,
      [
        args.posterId,
        types,
        storagePaths,
        previewPaths,
        sortOrders,
        isPrimary,
        widths,
        heights,
        durations,
      ] as unknown as never[],
    );
  }

  await conn.unsafe(
    `DELETE FROM poster_draft_media WHERE draft_id = $1`,
    [args.draft.draft_id] as unknown as never[],
  );
}

/**
 * Best-effort delete of already-promoted destination-bucket keys. Called
 * when the surrounding transaction fails AFTER the copy step ran. Each
 * failure is logged and swallowed — we're already on an error path.
 */
export async function rollbackPromotedObjects(args: {
  readonly storage: AsyncStorageClient;
  readonly bucket: string;
  readonly keys: readonly string[];
}): Promise<void> {
  if (args.keys.length === 0) return;
  const results = await Promise.allSettled(
    args.keys.map((key) => args.storage.deleteObject(args.bucket, key)),
  );
  for (let i = 0; i < args.keys.length; i++) {
    const r = results[i];
    const key = args.keys[i];
    if (r && r.status === "rejected") {
      console.warn(
        `[publish] Failed to roll back promoted media object ${args.bucket}/${key}:`,
        r.reason,
      );
    }
  }
}

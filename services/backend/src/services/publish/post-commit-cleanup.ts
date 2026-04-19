/**
 * Post-commit best-effort deletion of draft-bucket originals.
 *
 * Runs AFTER `sql.begin(...)` commits successfully:
 *
 *   DB + posters-bucket are already consistent; a delete failure here
 *   is strictly a cleanup leak (not a publish failure). Log and move on.
 *
 * GUARDRAIL: mirror the promote-side guards exactly — when the buckets
 * are equal / missing or the storage backend cannot copy, we never copied
 * into the posters bucket. Deleting the draft originals in that case
 * would leave rows pointing at keys whose only copy is gone.
 */

import type { AsyncStorageClient } from "../../storage/async";

export interface CleanupDraftOriginalsArgs {
  readonly storage: AsyncStorageClient;
  readonly srcBucket: string | null;
  readonly dstBucket: string | null;
  /**
   * Draft-bucket keys that were **actually** promoted (copied) to the
   * posters bucket. Must NOT include optional derivative keys that the
   * copy step skipped on transient failure — deleting those from the
   * drafts bucket would permanently drop the derivative (no copy
   * landed in posters).
   */
  readonly keys: readonly string[];
}

/**
 * Delete every draft-bucket object we previously promoted. Each failure
 * is logged and swallowed. Never throws.
 */
export async function cleanupPromotedDraftOriginals(
  args: CleanupDraftOriginalsArgs,
): Promise<void> {
  if (
    !args.srcBucket ||
    !args.dstBucket ||
    args.srcBucket === args.dstBucket
  ) {
    return;
  }
  if (args.keys.length === 0) return;

  const results = await Promise.allSettled(
    args.keys.map((key) => args.storage.deleteObject(args.srcBucket!, key)),
  );
  for (let i = 0; i < args.keys.length; i++) {
    const r = results[i];
    const key = args.keys[i];
    if (r && r.status === "rejected") {
      console.warn(
        `[publish] Failed to delete promoted draft original ${args.srcBucket}/${key}:`,
        r.reason,
      );
    }
  }
}

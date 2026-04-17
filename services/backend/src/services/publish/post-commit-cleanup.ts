/**
 * Post-commit best-effort deletion of draft-bucket originals.
 *
 * Port of `publish_service.py::_cleanup_promoted_draft_originals`
 * (lines 538-580). Runs AFTER `sql.begin(...)` commits successfully:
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
import type { DraftMediaRow } from "./draft-select";
import { iterMediaKeys } from "./media";

export interface CleanupDraftOriginalsArgs {
  readonly storage: AsyncStorageClient;
  readonly srcBucket: string | null;
  readonly dstBucket: string | null;
  readonly mediaRows: readonly DraftMediaRow[];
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
  const keys = iterMediaKeys(args.mediaRows);
  if (keys.length === 0) return;

  const results = await Promise.allSettled(
    keys.map((key) => args.storage.deleteObject(args.srcBucket!, key)),
  );
  for (let i = 0; i < keys.length; i++) {
    const r = results[i];
    const key = keys[i];
    if (r && r.status === "rejected") {
      console.warn(
        `[publish] Failed to delete promoted draft original ${args.srcBucket}/${key}:`,
        r.reason,
      );
    }
  }
}

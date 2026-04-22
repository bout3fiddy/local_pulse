import type { Sql } from "postgres";
import {
  checkDraftOwnership,
  fetchDraftMediaCounts,
} from "../../../db/queries/draft-media";
import { checkDraftMediaLimits, type MediaType } from "../media-limits";

export interface PreflightArgs {
  readonly sql: Sql;
  readonly draftId: string;
  readonly userEmail: string;
  readonly mediaType: MediaType;
  readonly maxTotal: number;
  readonly maxVideo: number;
}

/**
 * Optimistic ownership + cap probe before any expensive work kicks off.
 *
 * Returns `{ owns: false }` when the draft is missing or owned by
 * someone else (caller should 404). Throws `DraftMediaLimitError` when
 * the cap is already full (mapped to 413 by `mapUploadError`).
 *
 * This is an optimisation only — the authoritative concurrency guard
 * is the cap re-check inside `insertMediaRowTx` under a row lock.
 */
export async function preflightUpload(
  args: PreflightArgs,
): Promise<{ owns: boolean }> {
  const owns = await checkDraftOwnership(args.sql, args.draftId, args.userEmail);
  if (!owns) return { owns: false };

  const counts = await fetchDraftMediaCounts(args.sql, args.draftId);
  checkDraftMediaLimits({
    totalCount: counts.total,
    videoCount: counts.videos,
    mediaType: args.mediaType,
    maxTotal: args.maxTotal,
    maxVideo: args.maxVideo,
  });
  return { owns: true };
}

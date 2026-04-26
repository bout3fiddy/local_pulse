import type { Sql } from "postgres";
import {
  clearDraftPrimaryMedia,
  fetchDraftMediaCounts,
  insertDraftMedia,
  lockDraftOwnerForUpdate,
} from "../../../db/queries/draft-media";
import type { DraftMediaRowRaw } from "../serializer";
import { checkDraftMediaLimits, type MediaType } from "../media-limits";
import { DraftNotFoundInTxError } from "./errors";
import type { UploadedArtifacts } from "./upload";

interface InsertArgs {
  readonly sql: Sql;
  readonly draftId: string;
  readonly userEmail: string;
  readonly mediaType: MediaType;
  readonly sortOrder: number;
  readonly isPrimary: boolean;
  readonly maxTotal: number;
  readonly maxVideo: number;
  readonly uploaded: UploadedArtifacts;
}

/**
 * Persist a new draft-media row under a `SELECT ... FOR UPDATE` lock.
 *
 * The lock + in-tx cap re-check is what actually prevents concurrent
 * uploaders from racing past the per-draft limit (the pre-flight in
 * `preflightUpload` is only an optimisation for the common case).
 *
 * Throws:
 * - {@link DraftNotFoundInTxError} — draft vanished between preflight and lock
 * - {@link DraftMediaLimitError} — a concurrent uploader filled the quota
 */
export async function insertMediaRowTx(args: InsertArgs): Promise<DraftMediaRowRaw> {
  return await args.sql.begin(async (tx) => {
    const owns = await lockDraftOwnerForUpdate(tx, args.draftId, args.userEmail);
    if (!owns) throw new DraftNotFoundInTxError(args.draftId);

    const counts = await fetchDraftMediaCounts(tx, args.draftId);
    checkDraftMediaLimits({
      totalCount: counts.total,
      videoCount: counts.videos,
      mediaType: args.mediaType,
      maxTotal: args.maxTotal,
      maxVideo: args.maxVideo,
    });

    if (args.isPrimary) {
      await clearDraftPrimaryMedia(tx, args.draftId);
    }
    const row = await insertDraftMedia(tx, {
      draftId: args.draftId,
      mediaType: args.mediaType,
      storagePath: args.uploaded.objectPath,
      previewPath: args.uploaded.previewPath,
      sortOrder: args.sortOrder,
      isPrimary: args.isPrimary,
    });
    if (!row) throw new Error("insertDraftMedia returned no row");
    return row;
  });
}

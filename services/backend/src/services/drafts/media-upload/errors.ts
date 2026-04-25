import {
  ImageValidationError,
} from "../../../shared/image-validator";
import { VideoValidationError } from "../../../shared/video-validator";
import { VideoTranscodeError } from "../../../shared/video-transcoder";
import {
  simpleError,
  structuredError,
} from "../../../shared/error-responses";
import { DraftMediaLimitError } from "../media-limits";

/** Thrown inside the tx closure when the draft disappeared between
 * pre-flight and the locked re-check. Carries the `draftId` so
 * {@link mapUploadError} can surface it in the 404 envelope.
 */
export class DraftNotFoundInTxError extends Error {
  readonly draftId: string;
  constructor(draftId: string) {
    super(`Draft ${draftId} not found in tx`);
    this.name = "DraftNotFoundInTxError";
    this.draftId = draftId;
  }
}

export interface UploadErrorResponse {
  readonly body:
    | ReturnType<typeof simpleError>
    | ReturnType<typeof structuredError>;
  readonly status: 400 | 404 | 413 | 500;
}

/**
 * Central error → HTTP response mapper for the draft-media upload path.
 *
 * Returns a response envelope when `err` matches one of the known typed
 * errors. Returns `null` when the error is unknown — callers must log
 * and re-raise (or return 500) in that case, so unexpected failures
 * stay visible.
 */
export function mapUploadError(err: unknown): UploadErrorResponse | null {
  if (err instanceof DraftMediaLimitError) {
    return { body: simpleError(err.message), status: 413 };
  }
  if (err instanceof ImageValidationError || err instanceof VideoValidationError) {
    return { body: simpleError(err.message), status: 400 };
  }
  if (err instanceof VideoTranscodeError) {
    return { body: simpleError(err.message), status: 400 };
  }
  if (err instanceof DraftNotFoundInTxError) {
    return {
      body: structuredError(
        "draft_not_found",
        { draft_id: err.draftId },
        `Draft ${err.draftId} disappeared between media upload preflight and DB insert — likely a concurrent delete. Run \`localpulse drafts list --json\` and re-upload to a current draft.`,
      ),
      status: 404,
    };
  }
  return null;
}

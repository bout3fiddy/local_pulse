import {
  ImageValidationError,
} from "../../../shared/image-validator";
import { VideoValidationError } from "../../../shared/video-validator";
import { VideoTranscodeError } from "../../../shared/video-transcoder";
import { simpleError } from "../../../shared/error-responses";
import { DraftMediaLimitError } from "../media-limits";

/** Thrown inside the tx closure when the draft disappeared between
 * pre-flight and the locked re-check. Mapped to 404 by {@link mapUploadError}.
 */
export class DraftNotFoundInTxError extends Error {
  constructor() {
    super("Draft not found");
    this.name = "DraftNotFoundInTxError";
  }
}

export interface UploadErrorResponse {
  readonly body: ReturnType<typeof simpleError>;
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
    return { body: simpleError("Draft not found"), status: 404 };
  }
  return null;
}

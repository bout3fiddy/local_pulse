import { validateImageUpload } from "../../../shared/image-validator";
import { validateVideoUpload } from "../../../shared/video-validator";
import type { MediaType } from "../media-limits";

export interface ValidatedBytes {
  readonly bytes: Uint8Array;
  readonly ext: string;
}

/**
 * Strict byte-level validation for an uploaded file. Throws
 * `ImageValidationError` / `VideoValidationError` on rejection; those
 * get mapped to 400 by `mapUploadError`.
 */
export async function validateMediaBytes(args: {
  readonly file: File;
  readonly bytes: Uint8Array;
  readonly mediaType: MediaType;
  readonly maxVideoUploadBytes: number;
}): Promise<ValidatedBytes> {
  if (args.mediaType === "video") {
    const result = validateVideoUpload({
      filename: args.file.name,
      contentType: args.file.type || null,
      content: args.bytes,
      maxBytes: args.maxVideoUploadBytes,
    });
    return { bytes: args.bytes, ext: result.ext };
  }
  const result = await validateImageUpload(args.file.name, args.bytes);
  return { bytes: args.bytes, ext: result.ext };
}

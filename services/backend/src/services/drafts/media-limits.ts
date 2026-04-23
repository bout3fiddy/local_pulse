/**
 * Draft media limit enforcement.
 *
 * Caps come from settings (`media.maxPosterMediaFiles`,
 * `media.maxPosterVideoFiles`). The route layer checks *before* the
 * upload proceeds and *again* inside the transaction so concurrent
 * uploaders can't race past the cap.
 */

/** Canonical media-type union, shared across the upload pipeline. */
export type MediaType = "image" | "video";
export const MEDIA_TYPES: ReadonlySet<MediaType> = new Set(["image", "video"]);

export class DraftMediaLimitError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "DraftMediaLimitError";
  }
}

export interface DraftMediaLimitsArgs {
  readonly totalCount: number;
  readonly videoCount: number;
  readonly mediaType: MediaType;
  readonly maxTotal: number;
  readonly maxVideo: number;
}

/**
 * Raise when adding one more media item of `mediaType` would exceed
 * either the total-count cap or the per-type video cap.
 */
export function checkDraftMediaLimits(args: DraftMediaLimitsArgs): void {
  if (args.totalCount + 1 > args.maxTotal) {
    throw new DraftMediaLimitError("Draft media limit reached");
  }
  if (args.mediaType === "video" && args.videoCount + 1 > args.maxVideo) {
    throw new DraftMediaLimitError("Draft video limit reached");
  }
}

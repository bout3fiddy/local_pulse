/**
 * Draft media preview generation.
 *
 * Image path — port of
 * `src/local_pulse/public_runtime/services/draft_media_preview.py`.
 * Produces a 480px-max WebP thumbnail via `sharp` (descending quality
 * ladder). Never raises: a failure returns null and the serializer falls
 * back to the full-res signed URL so the upload is not blocked.
 *
 * Video path — uses `extractPosterFrame` (ffmpeg) to decode a PNG frame
 * at the configured offset, then runs the image pipeline to produce a
 * WebP preview with the same shape as image previews. Same leniency:
 * any failure returns null. Python declared but never implemented this
 * pipeline; the TS port closes the gap before cutover.
 */

import sharp from "sharp";

import { getSettings } from "../../config/env";
import {
  compressToPolicy,
  prepareImage,
} from "../../shared/image-transformer";
import {
  extractPosterFrame,
  type FfmpegSpawn,
} from "../../shared/video-transcoder";

export const DRAFT_PREVIEW_MAX_DIMENSION = 480;
export const DRAFT_PREVIEW_WEBP_QUALITY_START = 85;
export const DRAFT_PREVIEW_WEBP_QUALITY_MIN = 60;
export const DRAFT_PREVIEW_TARGET_BYTES = 150 * 1024;
export const DRAFT_PREVIEW_SUFFIX = ".webp";
export const DRAFT_PREVIEW_CONTENT_TYPE = "image/webp";

export interface DraftPreview {
  readonly content: Uint8Array;
  readonly contentType: string;
  readonly suffix: string;
}

function toBuffer(bytes: Uint8Array): Buffer {
  return Buffer.from(bytes.buffer, bytes.byteOffset, bytes.byteLength);
}

async function encodeWebpPreview(imageBytes: Uint8Array): Promise<Buffer> {
  const prepared = () =>
    prepareImage(imageBytes, {
      resizeMaxDimension: DRAFT_PREVIEW_MAX_DIMENSION,
    });
  return compressToPolicy(prepared, {
    qualityStart: DRAFT_PREVIEW_WEBP_QUALITY_START,
    qualityMin: DRAFT_PREVIEW_WEBP_QUALITY_MIN,
    targetSizeBytes: DRAFT_PREVIEW_TARGET_BYTES,
  });
}

/**
 * Build a WebP thumbnail from uploaded image bytes. Returns null on any
 * decode/resize failure — thumbnails are best-effort. The serializer
 * reuses the full-res URL when a preview is missing.
 */
export async function buildDraftImagePreview(
  imageBytes: Uint8Array,
): Promise<DraftPreview | null> {
  try {
    // `sharp({ failOn: "none" })` tolerates truncated-but-readable inputs.
    const buffer = toBuffer(imageBytes);
    const raw = await sharp(buffer, { failOn: "none" })
      .rotate()
      .toBuffer();
    const encoded = await encodeWebpPreview(new Uint8Array(raw));
    return {
      content: new Uint8Array(
        encoded.buffer,
        encoded.byteOffset,
        encoded.byteLength,
      ),
      contentType: DRAFT_PREVIEW_CONTENT_TYPE,
      suffix: DRAFT_PREVIEW_SUFFIX,
    };
  } catch (err) {
    console.warn("[drafts] Failed to build draft image preview:", err);
    return null;
  }
}

export interface VideoPreviewOverrides {
  readonly spawn?: FfmpegSpawn;
}

/**
 * Build a WebP poster-frame preview for a video upload. Extracts a PNG
 * frame via ffmpeg at `offsetSeconds`, then reuses the image pipeline
 * for consistent sizing/quality. Returns null on ffmpeg failure.
 */
export async function buildDraftVideoPreview(
  videoBytes: Uint8Array,
  offsetSeconds: number,
  overrides: VideoPreviewOverrides = {},
): Promise<DraftPreview | null> {
  const settings = getSettings();
  try {
    const png = await extractPosterFrame(videoBytes, {
      ffmpegPath: settings.media.ffmpegPath,
      offsetSeconds,
      spawn: overrides.spawn,
    });
    const encoded = await encodeWebpPreview(new Uint8Array(png));
    return {
      content: new Uint8Array(
        encoded.buffer,
        encoded.byteOffset,
        encoded.byteLength,
      ),
      contentType: DRAFT_PREVIEW_CONTENT_TYPE,
      suffix: DRAFT_PREVIEW_SUFFIX,
    };
  } catch (err) {
    console.warn("[drafts] Failed to build draft video preview:", err);
    return null;
  }
}

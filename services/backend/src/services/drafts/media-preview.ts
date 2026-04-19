/**
 * Draft media preview generation.
 *
 * Returns null on any failure — thumbnails are best-effort and the
 * serializer falls back to the full-res signed URL so the upload is
 * never blocked by a preview error.
 */

import type { Sharp } from "sharp";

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

function wrapPreview(encoded: Buffer): DraftPreview {
  return {
    content: new Uint8Array(
      encoded.buffer,
      encoded.byteOffset,
      encoded.byteLength,
    ),
    contentType: DRAFT_PREVIEW_CONTENT_TYPE,
    suffix: DRAFT_PREVIEW_SUFFIX,
  };
}

async function encodeFromPipeline(
  pipelineFactory: () => Sharp,
): Promise<Buffer> {
  return compressToPolicy(pipelineFactory, {
    qualityStart: DRAFT_PREVIEW_WEBP_QUALITY_START,
    qualityMin: DRAFT_PREVIEW_WEBP_QUALITY_MIN,
    targetSizeBytes: DRAFT_PREVIEW_TARGET_BYTES,
  });
}

export async function buildDraftImagePreview(
  imageBytes: Uint8Array,
): Promise<DraftPreview | null> {
  try {
    // Single sharp pipeline: EXIF rotate + resize + quality-ladder encode.
    // `compressToPolicy` runs the factory once per quality attempt, so the
    // caller gets the same leniency as `sharp({ failOn: "none" })` without
    // decoding-then-re-decoding the input.
    const encoded = await encodeFromPipeline(() =>
      prepareImage(imageBytes, {
        resizeMaxDimension: DRAFT_PREVIEW_MAX_DIMENSION,
      }),
    );
    return wrapPreview(encoded);
  } catch (err) {
    console.warn("[drafts] Failed to build draft image preview:", err);
    return null;
  }
}

export interface VideoPreviewOverrides {
  readonly spawn?: FfmpegSpawn;
}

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
    const encoded = await encodeFromPipeline(() =>
      prepareImage(new Uint8Array(png), {
        resizeMaxDimension: DRAFT_PREVIEW_MAX_DIMENSION,
      }),
    );
    return wrapPreview(encoded);
  } catch (err) {
    console.warn("[drafts] Failed to build draft video preview:", err);
    return null;
  }
}

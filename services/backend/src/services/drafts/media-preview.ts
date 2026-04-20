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

// Mirrors DEFAULT_GRID_WIDTHS in
// services/public-runtime/src/utils/imageSources.ts — the frontend builds
// `srcset` URLs at exactly these widths and 404s when derivatives are missing.
export const DRAFT_DERIVATIVE_WIDTHS = [320, 480, 640] as const;
export const DRAFT_DERIVATIVE_SUFFIX = ".webp";
export const DRAFT_DERIVATIVE_CONTENT_TYPE = "image/webp";

export interface DraftPreview {
  readonly content: Uint8Array;
  readonly contentType: string;
  readonly suffix: string;
}

export interface DraftDerivative {
  readonly width: number;
  readonly content: Uint8Array;
  readonly contentType: typeof DRAFT_DERIVATIVE_CONTENT_TYPE;
}

/**
 * Build the R2 key for a derivative. Single-sources the
 * `{parent}/derivatives/{width}/{stem}.webp` convention the frontend's
 * `imageSources.ts` expects.
 */
export function derivativeKeyFor(
  parentPath: string,
  stem: string,
  width: number,
): string {
  return `${parentPath}/derivatives/${width}/${stem}${DRAFT_DERIVATIVE_SUFFIX}`;
}

/**
 * Derive the three derivative keys that the frontend's `srcset` expects
 * for a given primary storage path. Used by the publish pipeline to copy
 * derivative objects from the drafts bucket to the posters bucket without
 * needing an extra DB column.
 *
 * Returns `[]` when the path cannot be split into `{parent}/{filename}`.
 */
export function derivativeKeysForStoragePath(
  storagePath: string,
): readonly string[] {
  const segments = storagePath.split("/");
  if (segments.length < 2) return [];
  const filename = segments.at(-1) ?? "";
  const parent = segments.slice(0, -1).join("/");
  const stem = filename.replace(/\.[^.]*$/, "");
  if (!stem) return [];
  return DRAFT_DERIVATIVE_WIDTHS.map((w) => derivativeKeyFor(parent, stem, w));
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

/**
 * Build responsive WebP derivatives at `DRAFT_DERIVATIVE_WIDTHS` for the
 * frontend's `srcset`. Widths are encoded concurrently — sharp releases
 * the event loop during native encoding, so three parallel pipelines cut
 * upload latency without starving the runtime. A failure at one width is
 * logged and skipped; the others still ship.
 */
export async function buildDraftImageDerivatives(
  imageBytes: Uint8Array,
): Promise<readonly DraftDerivative[]> {
  const results = await Promise.allSettled(
    DRAFT_DERIVATIVE_WIDTHS.map((width) =>
      encodeFromPipeline(() =>
        prepareImage(imageBytes, { resizeMaxDimension: width }),
      ),
    ),
  );

  const out: DraftDerivative[] = [];
  for (let i = 0; i < results.length; i++) {
    const r = results[i];
    const width = DRAFT_DERIVATIVE_WIDTHS[i];
    if (!r || width === undefined) continue;
    if (r.status === "fulfilled") {
      const encoded = r.value;
      out.push({
        width,
        content: new Uint8Array(
          encoded.buffer,
          encoded.byteOffset,
          encoded.byteLength,
        ),
        contentType: DRAFT_DERIVATIVE_CONTENT_TYPE,
      });
    } else {
      console.warn(
        `[drafts] Failed to build draft image derivative (width=${width}):`,
        r.reason,
      );
    }
  }
  return out;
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

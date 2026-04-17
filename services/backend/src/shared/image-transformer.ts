/**
 * Image transformation helpers.
 *
 * Port of `shared/image_transformer.py` with Pillow → `sharp`. Semantics:
 *   - `prepareImage` auto-rotates via EXIF (`sharp#rotate()`) and resizes so
 *     the longest side fits within `resizeMaxDimension` (no-op when already
 *     within bounds).
 *   - `compressToPolicy` walks a descending quality ladder to produce WebP
 *     bytes that fit `targetSizeBytes` (falling back to the smallest variant
 *     when none fit).
 *
 * The avatar pipeline chains `prepareImage` → center-crop-to-square → final
 * `resize(512, 512, { fit: "cover" })` → `webp({ quality: 85 })`.
 */

import sharp, { type Sharp } from "sharp";

import { ImageProcessingError } from "./image-validator";

export const DEFAULT_MAX_IMAGE_SIZE_BYTES = 20 * 1024 * 1024;
export const DEFAULT_RESIZE_MAX_DIMENSION = 2048;
export const DEFAULT_WEBP_QUALITY = 85;
export const DEFAULT_FALLBACK_QUALITY = 60;
export const DEFAULT_QUALITY_STEP = 5;

export interface ImageCompressionPolicy {
  readonly qualityStart: number;
  readonly qualityMin: number;
  readonly qualityStep?: number;
  readonly targetSizeBytes?: number;
  readonly maxSizeBytes?: number;
  readonly effort?: number;
}

export function qualityCandidates(policy: ImageCompressionPolicy): number[] {
  const step = Math.max(1, policy.qualityStep ?? DEFAULT_QUALITY_STEP);
  if (policy.qualityStart < policy.qualityMin) {
    return [policy.qualityStart];
  }
  const out: number[] = [];
  for (let q = policy.qualityStart; q >= policy.qualityMin; q -= step) {
    out.push(q);
  }
  return out;
}

export interface PrepareOptions {
  readonly resizeMaxDimension: number;
}

/**
 * Auto-rotate via EXIF and resize so the longest side fits within
 * `resizeMaxDimension`. Returns a detached `sharp` pipeline — callers own
 * its finalization (`.webp()` / `.jpeg()` / `.toBuffer()`).
 */
export function prepareImage(
  buffer: Uint8Array,
  options: PrepareOptions,
): Sharp {
  // `sharp.rotate()` with no args auto-orients from EXIF.
  return sharp(buffer).rotate().resize({
    width: options.resizeMaxDimension,
    height: options.resizeMaxDimension,
    fit: "inside",
    withoutEnlargement: true,
  });
}

/**
 * Walk the quality ladder producing WebP variants until one fits
 * `targetSizeBytes`. Throws `ImageProcessingError` if the smallest variant
 * still exceeds `maxSizeBytes`.
 *
 * `pipelineFactory` must return a *fresh* `sharp` pipeline on each call —
 * `sharp` instances are single-shot once `.toBuffer()` runs.
 */
export async function compressToPolicy(
  pipelineFactory: () => Sharp,
  policy: ImageCompressionPolicy,
): Promise<Buffer> {
  const maxSize = policy.maxSizeBytes ?? DEFAULT_MAX_IMAGE_SIZE_BYTES;
  const target = policy.targetSizeBytes ?? maxSize;

  let best: Buffer | null = null;
  for (const quality of qualityCandidates(policy)) {
    const pipeline = pipelineFactory().webp({
      quality,
      effort: policy.effort ?? 4,
    });
    const buf = await pipeline.toBuffer();
    best = buf;
    if (buf.byteLength <= target) {
      return buf;
    }
  }
  if (best === null) {
    throw new ImageProcessingError("Failed to encode image bytes");
  }
  if (best.byteLength > maxSize) {
    throw new ImageProcessingError(
      `Image too large even after compression: ${best.byteLength} bytes`,
    );
  }
  return best;
}

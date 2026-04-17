/**
 * Avatar upload pipeline.
 *
 * Port of `public_runtime/services/avatar_service.py`. Contract:
 *   1. Validate size + magic bytes.
 *   2. Auto-orient + center-crop to square + resize 512×512 `cover`.
 *   3. Encode WebP (quality 85).
 *   4. PUT to R2 under `avatars/{user_id}/{yyyymmdd_hhmm}.webp`.
 *   5. Return `{ avatar_path, avatar_url }`, where `avatar_url` is a
 *      presigned GET URL (matches Python `create_signed_url` behavior).
 *
 * The storage client is injected so unit tests can mock S3 without touching
 * the real AWS SDK and so WP-10 can later consolidate onto a shared R2 shim.
 */

import sharp from "sharp";

import { getSettings } from "../../config/env";
import {
  ImageProcessingError,
  validateFileSize,
  verifyImageContent,
} from "../../shared/image-validator";

/** Avatar size cap — 5 MB, matches `AVATAR_MAX_UPLOAD_BYTES` in Python. */
export const AVATAR_MAX_UPLOAD_BYTES = 5 * 1024 * 1024;

/** Final side length in pixels. */
export const AVATAR_DIMENSION = 512;

/** WebP quality baseline (mirrors Python `AVATAR_QUALITY_MAX`). */
export const AVATAR_WEBP_QUALITY = 85;

/** Content-Type we write to R2. */
export const AVATAR_CONTENT_TYPE = "image/webp";

export interface AvatarProcessingResult {
  readonly content: Buffer;
  readonly width: number;
  readonly height: number;
  readonly sizeBytes: number;
}

/**
 * Abstract storage surface used by the avatar pipeline. Kept minimal so the
 * tests can mock it and WP-10 can satisfy it with the unified R2 shim.
 */
export interface AvatarStorageClient {
  putObject(args: {
    readonly bucket: string;
    readonly key: string;
    readonly body: Buffer;
    readonly contentType: string;
  }): Promise<void>;

  signedGetUrl(args: {
    readonly bucket: string;
    readonly key: string;
    readonly ttlSeconds: number;
  }): Promise<string>;
}

export interface UploadAvatarArgs {
  readonly userId: string;
  readonly fileBytes: Uint8Array;
  readonly storage: AvatarStorageClient;
  /** Override for tests so the timestamp path is deterministic. */
  readonly now?: () => Date;
}

export interface UploadAvatarResult {
  readonly avatarPath: string;
  readonly avatarUrl: string;
}

/**
 * Mirror Python `validate_avatar_upload`: reject empty + oversize before we
 * bother with validator / sharp.
 */
export function validateAvatarUpload(fileBytes: Uint8Array): void {
  if (fileBytes.byteLength === 0) {
    throw new Error("Avatar upload is empty");
  }
  if (fileBytes.byteLength > AVATAR_MAX_UPLOAD_BYTES) {
    throw new Error("Avatar upload exceeds maximum size");
  }
}

/**
 * Transform raw bytes → 512×512 WebP. Extracted so tests can exercise the
 * sharp pipeline in isolation.
 */
export async function processAvatarUpload(
  fileBytes: Uint8Array,
): Promise<AvatarProcessingResult> {
  validateAvatarUpload(fileBytes);
  // Magic-byte gate ensures we never feed sharp non-image payloads.
  await verifyImageContent(fileBytes);
  validateFileSize(fileBytes);

  try {
    // `rotate()` with no args applies EXIF orientation. `resize(..., cover)`
    // is equivalent to Python's center-crop-to-square + resize(LANCZOS) for
    // square output dimensions.
    const content = await sharp(fileBytes)
      .rotate()
      .resize(AVATAR_DIMENSION, AVATAR_DIMENSION, {
        fit: "cover",
        position: "attention",
      })
      .webp({ quality: AVATAR_WEBP_QUALITY, effort: 4 })
      .toBuffer();

    return {
      content,
      width: AVATAR_DIMENSION,
      height: AVATAR_DIMENSION,
      sizeBytes: content.byteLength,
    };
  } catch (err) {
    if (err instanceof ImageProcessingError) throw err;
    throw new ImageProcessingError(
      `Failed to process avatar: ${(err as Error).message}`,
    );
  }
}

function pad(n: number, width: number): string {
  return n.toString().padStart(width, "0");
}

/**
 * Build the storage key `avatars/{user_id}/{yyyymmdd_hhmm}.webp` (mirrors
 * Python's layout — different extension because we moved to WebP).
 */
export function buildAvatarKey(userId: string, now: Date): string {
  const settings = getSettings();
  const prefix = settings.media.avatarStoragePrefix;
  const yyyy = now.getUTCFullYear();
  const mm = pad(now.getUTCMonth() + 1, 2);
  const dd = pad(now.getUTCDate(), 2);
  const hh = pad(now.getUTCHours(), 2);
  const mi = pad(now.getUTCMinutes(), 2);
  return `${prefix}/${userId}/${yyyy}${mm}${dd}_${hh}${mi}.webp`;
}

/**
 * End-to-end avatar upload: validate → transform → PUT → presign.
 */
export async function uploadAvatar(
  args: UploadAvatarArgs,
): Promise<UploadAvatarResult> {
  const settings = getSettings();
  const processed = await processAvatarUpload(args.fileBytes);
  const now = (args.now ?? (() => new Date()))();
  const key = buildAvatarKey(args.userId, now);

  await args.storage.putObject({
    bucket: settings.media.avatarBucketName,
    key,
    body: processed.content,
    contentType: AVATAR_CONTENT_TYPE,
  });

  const avatarUrl = await args.storage.signedGetUrl({
    bucket: settings.media.avatarBucketName,
    key,
    ttlSeconds: 3600,
  });

  return { avatarPath: key, avatarUrl };
}

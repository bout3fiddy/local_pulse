/**
 * Video upload validation.
 *
 * Port of `shared/video_validator.py`:
 *   - Filename sanitized (basename only; traversal rejected).
 *   - Extension allowlist: `.mp4`, `.mov`, `.webm`, `.m4v`.
 *   - MIME allowlist when the caller provides one: `video/mp4`,
 *     `video/quicktime`, `video/webm`, `video/x-m4v`.
 *   - Size bounds: >= 1024 bytes, <= `maxVideoUploadBytes` (from settings).
 *   - Magic-byte check: MP4/MOV/M4V carry `ftyp` in the first 64 bytes;
 *     WebM starts with the EBML signature `\x1a\x45\xdf\xa3`.
 *
 * Error surfaces are intentionally byte-compatible with the Python
 * surface so regression tests can port over.
 */

import * as path from "node:path";

import { sanitizeFilename as sanitizeBaseFilename } from "./image-validator";

export class VideoValidationError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "VideoValidationError";
  }
}

export const ALLOWED_VIDEO_EXTENSIONS: ReadonlySet<string> = new Set([
  ".mp4",
  ".mov",
  ".webm",
  ".m4v",
]);

export const ALLOWED_VIDEO_MIME_TYPES: ReadonlySet<string> = new Set([
  "video/mp4",
  "video/quicktime",
  "video/webm",
  "video/x-m4v",
]);

export const MIN_VIDEO_SIZE_BYTES = 1024;

function sortedSet(values: ReadonlySet<string>): string {
  return Array.from(values).sort().join(", ");
}

function sanitizeFilename(filename: string | null | undefined): string {
  try {
    return sanitizeBaseFilename(filename);
  } catch (err) {
    throw new VideoValidationError(
      err instanceof Error ? err.message : "Invalid filename",
    );
  }
}

export function validateVideoExtension(filename: string): string {
  const ext = path.extname(filename).toLowerCase();
  if (!ext) {
    throw new VideoValidationError("Video file must have an extension");
  }
  if (!ALLOWED_VIDEO_EXTENSIONS.has(ext)) {
    throw new VideoValidationError(
      `Video type '${ext}' not allowed. Allowed: ${sortedSet(ALLOWED_VIDEO_EXTENSIONS)}`,
    );
  }
  return ext;
}

function validateMimeType(contentType: string | null | undefined): void {
  if (!contentType) return;
  const normalized = contentType.split(";", 1)[0]!.trim().toLowerCase();
  if (!normalized.startsWith("video/")) return;
  if (!ALLOWED_VIDEO_MIME_TYPES.has(normalized)) {
    throw new VideoValidationError(
      `Invalid video content type '${contentType}'. Allowed: ${sortedSet(ALLOWED_VIDEO_MIME_TYPES)}`,
    );
  }
}

function validateSize(content: Uint8Array, maxBytes: number): void {
  const size = content.byteLength;
  if (size < MIN_VIDEO_SIZE_BYTES) {
    throw new VideoValidationError("Video file is too small");
  }
  if (size > maxBytes) {
    const maxMb = Math.floor(maxBytes / 1024 / 1024);
    throw new VideoValidationError(
      `Video is too large. Maximum size is ${maxMb}MB.`,
    );
  }
}

function verifySignature(content: Uint8Array): void {
  const header = content.slice(0, 64);
  // `ftyp` (bytes 4-7) identifies MP4/MOV/M4V containers. We search the
  // first 64 bytes for robustness (`ftyp` sometimes shifts in Apple MOV).
  const ftypBytes = new TextEncoder().encode("ftyp");
  for (let i = 0; i <= header.length - ftypBytes.length; i++) {
    let match = true;
    for (let j = 0; j < ftypBytes.length; j++) {
      if (header[i + j] !== ftypBytes[j]) {
        match = false;
        break;
      }
    }
    if (match) return;
  }
  // WebM / Matroska EBML header.
  if (
    header[0] === 0x1a &&
    header[1] === 0x45 &&
    header[2] === 0xdf &&
    header[3] === 0xa3
  ) {
    return;
  }
  throw new VideoValidationError("File is not a valid video");
}

export interface ValidatedVideoUpload {
  readonly ext: string;
  readonly content: Uint8Array;
}

export interface ValidateVideoUploadOptions {
  readonly filename: string | null | undefined;
  readonly contentType: string | null | undefined;
  readonly content: Uint8Array;
  readonly maxBytes: number;
}

/** Full video-upload validation pipeline — mirrors Python's `validate_video_upload`. */
export function validateVideoUpload(
  opts: ValidateVideoUploadOptions,
): ValidatedVideoUpload {
  const safeName = sanitizeFilename(opts.filename);
  const ext = validateVideoExtension(safeName);
  validateMimeType(opts.contentType);
  validateSize(opts.content, opts.maxBytes);
  verifySignature(opts.content);
  return { ext, content: opts.content };
}

/**
 * Image upload validation.
 *
 * Contract:
 *   1. Filename sanitized (strip path traversal) — basename only.
 *   2. Extension allowlist: `.jpg`, `.jpeg`, `.png`, `.gif`, `.webp`.
 *   3. Size bounds: >= 100 bytes, <= 20 MB.
 *   4. Magic-byte verification via `file-type` so callers reject non-image
 *      payloads with a spoofed extension.
 *
 * Every allowlist (extensions, MIME types, byte caps) comes from
 * `@localpulse/api-contracts`'s `MEDIA_POLICY` — this file does not
 * maintain its own copy.
 */

import * as path from "node:path";

import {
  IMAGE_EXTENSIONS,
  IMAGE_MIME_TYPES,
  isImageMimeType,
  MAX_IMAGE_BYTES,
  MIN_IMAGE_BYTES,
} from "@localpulse/api-contracts";
import { fileTypeFromBuffer } from "file-type";

/** Base class for image ingestion failures. */
export class ImageIngestionError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "ImageIngestionError";
  }
}

/** Raised when image loading fails. */
export class ImageLoadError extends ImageIngestionError {
  constructor(message: string) {
    super(message);
    this.name = "ImageLoadError";
  }
}

/** Raised when image processing fails. */
export class ImageProcessingError extends ImageIngestionError {
  constructor(message: string) {
    super(message);
    this.name = "ImageProcessingError";
  }
}

/** Raised when upload validation fails (mirrors `ImageValidationError`). */
export class ImageValidationError extends ImageIngestionError {
  constructor(message: string) {
    super(message);
    this.name = "ImageValidationError";
  }
}

export const ALLOWED_IMAGE_EXTENSIONS: ReadonlySet<string> = new Set(
  IMAGE_EXTENSIONS,
);

/** Minimum size in bytes. */
export const MIN_IMAGE_SIZE = MIN_IMAGE_BYTES;

/** Maximum size in bytes — 20 MB. */
export const MAX_IMAGE_SIZE = MAX_IMAGE_BYTES;

function sortedExtensions(exts: ReadonlySet<string>): string {
  return Array.from(exts).sort().join(", ");
}

/**
 * Return a safe basename; reject missing / traversal-only filenames.
 *
 * Mirrors `sanitize_upload_filename` — strips directory components and
 * rejects the single-dot / parent-dir sentinels.
 */
export function sanitizeFilename(filename: string | null | undefined): string {
  if (!filename) {
    throw new ImageValidationError(
      "Missing filename in upload. Please ensure the file has a valid filename.",
    );
  }
  const base = path.basename(filename);
  if (!base || base === "." || base === "..") {
    throw new ImageValidationError("Invalid filename");
  }
  return base;
}

/**
 * Validate extension against allowlist. Returns the canonical lowercase
 * extension (with leading dot), matching `validate_file_extension`.
 */
export function validateExtension(filename: string): string {
  const ext = path.extname(filename).toLowerCase();
  if (!ext) {
    throw new ImageValidationError(
      `File must have an extension. Allowed: ${sortedExtensions(ALLOWED_IMAGE_EXTENSIONS)}`,
    );
  }
  if (!ALLOWED_IMAGE_EXTENSIONS.has(ext)) {
    throw new ImageValidationError(
      `File type '${ext}' not allowed. Allowed types: ${sortedExtensions(ALLOWED_IMAGE_EXTENSIONS)}`,
    );
  }
  return ext;
}

/**
 * Validate the content byte-length is within [MIN_IMAGE_SIZE, MAX_IMAGE_SIZE].
 */
export function validateFileSize(content: Uint8Array): void {
  const size = content.byteLength;
  if (size < MIN_IMAGE_SIZE) {
    throw new ImageValidationError(
      `File too small (${size} bytes). Minimum: ${MIN_IMAGE_SIZE} bytes.`,
    );
  }
  if (size > MAX_IMAGE_SIZE) {
    const mb = (size / 1024 / 1024).toFixed(1);
    const maxMb = Math.floor(MAX_IMAGE_SIZE / 1024 / 1024);
    throw new ImageValidationError(
      `File too large (${mb}MB). Maximum: ${maxMb}MB.`,
    );
  }
}

/**
 * Verify bytes are a valid image by reading the magic-byte header via
 * `file-type`. Covers the PNG/JPEG/GIF/WebP set exhaustively for the
 * accepted extensions.
 */
export async function verifyImageContent(content: Uint8Array): Promise<void> {
  validateFileSize(content);

  const detected = await fileTypeFromBuffer(content);
  if (!detected || !isImageMimeType(detected.mime)) {
    const allowed = IMAGE_MIME_TYPES.map((m) => m.split("/")[1]!.toUpperCase())
      .join(", ");
    throw new ImageValidationError(
      `File is not a valid image. Please upload a ${allowed} image.`,
    );
  }
}

export interface ValidatedImageUpload {
  readonly ext: string;
  readonly content: Uint8Array;
}

/**
 * Complete validation pipeline: filename check → extension check →
 * content check. Callers pass the already-read file bytes plus the
 * original filename so this stays transport-agnostic.
 */
export async function validateImageUpload(
  filename: string | null | undefined,
  content: Uint8Array,
): Promise<ValidatedImageUpload> {
  const safe = sanitizeFilename(filename);
  const ext = validateExtension(safe);
  await verifyImageContent(content);
  return { ext, content };
}

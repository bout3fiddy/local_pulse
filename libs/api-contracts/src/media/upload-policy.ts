/**
 * Cross-runtime media upload policy.
 *
 * Single source of truth for:
 *   - allowed image / video MIME types
 *   - allowed image / video filename extensions
 *   - per-kind byte limits
 *   - per-poster file-count limits
 *   - the canonical extension → MIME map (e.g. `jpg → image/jpeg`,
 *     `mov → video/quicktime`).
 *
 * Consumers (backend validators + upload routes, frontend client-side
 * picker, CLI upload client) import from here so the four previously
 * parallel allowlists cannot drift again. The `canonicalContentType`
 * helper fixes the historical `image/.jpg` / `video/.mp4` formation bug
 * by normalizing the leading dot before lookup.
 */

/** Image MIME allowlist. */
export const IMAGE_MIME_TYPES = [
  "image/jpeg",
  "image/png",
  "image/gif",
  "image/webp",
] as const;
export type ImageMimeType = (typeof IMAGE_MIME_TYPES)[number];

/** Video MIME allowlist. */
export const VIDEO_MIME_TYPES = [
  "video/mp4",
  "video/quicktime",
  "video/webm",
  "video/x-m4v",
] as const;
export type VideoMimeType = (typeof VIDEO_MIME_TYPES)[number];

/** Image extensions (lowercase, with leading dot). */
export const IMAGE_EXTENSIONS = [
  ".jpg",
  ".jpeg",
  ".png",
  ".gif",
  ".webp",
] as const;
export type ImageExtension = (typeof IMAGE_EXTENSIONS)[number];

/** Video extensions (lowercase, with leading dot). */
export const VIDEO_EXTENSIONS = [".mp4", ".mov", ".webm", ".m4v"] as const;
export type VideoExtension = (typeof VIDEO_EXTENSIONS)[number];

/** Canonical extension → MIME type table. */
export const EXTENSION_TO_CONTENT_TYPE: Readonly<Record<string, string>> = {
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".png": "image/png",
  ".gif": "image/gif",
  ".webp": "image/webp",
  ".mp4": "video/mp4",
  ".mov": "video/quicktime",
  ".webm": "video/webm",
  ".m4v": "video/x-m4v",
};

// -- byte limits -------------------------------------------------------------

const MB = 1024 * 1024;
const KB = 1024;
/** Maximum image bytes — 20 MB. */
export const MAX_IMAGE_BYTES = 20 * MB;
/**
 * Minimum image bytes — content-quality floor. The 2026-04-24 ingest
 * incident pushed ~49 events through with ImageMagick grayscale stubs at
 * 1.3 KB and 3.9 KB; raising this past those values closes the byte-shape
 * loophole where any JPEG-magic-bytes header passed validation regardless
 * of pixel content. A real 1200×1800 poster at JPEG quality 85 lands at
 * 150–400 KB; a WebP at the same dims at 60–150 KB. 20 KB clears every
 * legitimate poster we've seen and rejects every known placeholder stub.
 */
export const MIN_IMAGE_BYTES = 20 * KB;
/** Maximum video bytes — 100 MB hard cap; env may lower this. */
export const MAX_VIDEO_BYTES = 100 * MB;
/**
 * Minimum video bytes — content-quality floor. A 3-second 320×240 H.264
 * clip lands at ~150 KB; anything smaller is either truncated or a
 * placeholder stub. The 100 KB floor catches the latter without
 * rejecting low-bitrate legitimate clips.
 */
export const MIN_VIDEO_BYTES = 100 * KB;
/**
 * Minimum image dimension (shorter side, in pixels). Real event posters
 * originate at 800–2400 px on the short side; the 200×200 / 400×600
 * incident fixtures are well under. 600 px catches Instagram-style
 * 1080×1080 flyers and rejects the placeholder stubs.
 */
export const MIN_IMAGE_DIMENSION = 600;
/**
 * Minimum video dimension (shorter frame side, in pixels). Currently
 * mirrors `MIN_IMAGE_DIMENSION`; promote per `media_type` in a follow-up
 * if Reels-style 480p verticals need an exception.
 */
export const MIN_VIDEO_DIMENSION = 600;
/** Maximum avatar bytes — 5 MB. */
export const MAX_AVATAR_BYTES = 5 * MB;
/**
 * Minimum avatar bytes — truncation floor only. Avatars do not share the
 * raised poster content-quality floor: a small PNG portrait at 256×256
 * legitimately compresses well below 20 KB, and avatars are not the
 * editorial surface the poster floor is meant to police.
 */
export const MIN_AVATAR_BYTES = 100;

// -- file-count limits -------------------------------------------------------

/** Maximum media items per poster across image + video. */
export const MAX_POSTER_MEDIA_FILES = 3;
/** Maximum video items per poster. */
export const MAX_POSTER_VIDEO_FILES = 1;

// ---------------------------------------------------------------------------

const IMAGE_EXTENSION_SET: ReadonlySet<string> = new Set(IMAGE_EXTENSIONS);
const VIDEO_EXTENSION_SET: ReadonlySet<string> = new Set(VIDEO_EXTENSIONS);
const IMAGE_MIME_SET: ReadonlySet<string> = new Set(IMAGE_MIME_TYPES);
const VIDEO_MIME_SET: ReadonlySet<string> = new Set(VIDEO_MIME_TYPES);

/**
 * Normalize an extension input: strip a leading dot if present, lowercase,
 * and return with a leading dot. Returns an empty string when `ext` is
 * empty or otherwise unusable.
 */
function normalizeExt(ext: string): string {
  if (!ext) return "";
  const lowered = ext.toLowerCase();
  return lowered.startsWith(".") ? lowered : `.${lowered}`;
}

/**
 * Return the canonical `Content-Type` for a known extension. The helper
 * accepts input with or without a leading dot — the historical bug was
 * `image/${result.ext}` where `result.ext` was `.jpg`, producing
 * `image/.jpg`. Call this instead.
 *
 * Throws if the extension is not in the allowlist — callers should
 * validate extensions against `IMAGE_EXTENSIONS` / `VIDEO_EXTENSIONS`
 * before asking for a canonical MIME.
 */
export function canonicalContentType(ext: string): string {
  const normalized = normalizeExt(ext);
  const mime = EXTENSION_TO_CONTENT_TYPE[normalized];
  if (!mime) {
    throw new Error(`Unknown media extension: ${ext}`);
  }
  return mime;
}

/** True when `ext` is an allowed image extension (dot optional). */
export function isImageExtension(ext: string): boolean {
  return IMAGE_EXTENSION_SET.has(normalizeExt(ext));
}

/** True when `ext` is an allowed video extension (dot optional). */
export function isVideoExtension(ext: string): boolean {
  return VIDEO_EXTENSION_SET.has(normalizeExt(ext));
}

/** True when `mime` is an allowed image MIME. */
export function isImageMimeType(mime: string): boolean {
  return IMAGE_MIME_SET.has(mime);
}

/** True when `mime` is an allowed video MIME. */
export function isVideoMimeType(mime: string): boolean {
  return VIDEO_MIME_SET.has(mime);
}

/**
 * The canonical export consumers should reference directly. Grouped so
 * the shape is greppable from anywhere in the monorepo.
 */
export const MEDIA_POLICY = {
  imageMimeTypes: IMAGE_MIME_TYPES,
  videoMimeTypes: VIDEO_MIME_TYPES,
  imageExtensions: IMAGE_EXTENSIONS,
  videoExtensions: VIDEO_EXTENSIONS,
  extensionToContentType: EXTENSION_TO_CONTENT_TYPE,
  maxImageBytes: MAX_IMAGE_BYTES,
  minImageBytes: MIN_IMAGE_BYTES,
  maxVideoBytes: MAX_VIDEO_BYTES,
  minVideoBytes: MIN_VIDEO_BYTES,
  minImageDimension: MIN_IMAGE_DIMENSION,
  minVideoDimension: MIN_VIDEO_DIMENSION,
  maxAvatarBytes: MAX_AVATAR_BYTES,
  minAvatarBytes: MIN_AVATAR_BYTES,
  maxPosterMediaFiles: MAX_POSTER_MEDIA_FILES,
  maxPosterVideoFiles: MAX_POSTER_VIDEO_FILES,
} as const;

export type MediaPolicy = typeof MEDIA_POLICY;

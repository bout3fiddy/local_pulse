/**
 * Client-side file-picker validation.
 *
 * All allowlists and byte caps come from `@localpulse/api-contracts`'s
 * `MEDIA_POLICY` so the browser accepts exactly what the backend
 * accepts — WP-02 consolidation.
 */
import {
  IMAGE_MIME_TYPES,
  MAX_IMAGE_BYTES,
  MAX_POSTER_MEDIA_FILES,
  MAX_POSTER_VIDEO_FILES,
  MAX_VIDEO_BYTES,
  VIDEO_MIME_TYPES,
} from '@localpulse/api-contracts';

// Client picker historically narrowed the image allowlist to JPEG/PNG/WebP
// (no GIF) and capped videos to MP4. Keep that narrower shape in the UI
// until a product decision widens it; the backend still enforces the
// full contract list.
export const ACCEPTED_IMAGE_TYPES: readonly string[] = IMAGE_MIME_TYPES.filter(
  (t) => t !== 'image/gif',
);
const ACCEPTED_VIDEO_TYPES: readonly string[] = VIDEO_MIME_TYPES.filter(
  (t) => t === 'video/mp4',
);
const ACCEPTED_MEDIA_TYPES: readonly string[] = [
  ...ACCEPTED_IMAGE_TYPES,
  ...ACCEPTED_VIDEO_TYPES,
];

export const MAX_IMAGE_FILE_SIZE_BYTES = MAX_IMAGE_BYTES;
const MAX_VIDEO_FILE_SIZE_BYTES = MAX_VIDEO_BYTES;
export const MAX_IMAGE_FILE_SIZE_MB = Math.floor(
  MAX_IMAGE_FILE_SIZE_BYTES / 1024 / 1024,
);
export const MAX_VIDEO_FILE_SIZE_MB = Math.floor(
  MAX_VIDEO_FILE_SIZE_BYTES / 1024 / 1024,
);
export const MAX_MEDIA_FILES = MAX_POSTER_MEDIA_FILES;
const MAX_VIDEO_FILES = MAX_POSTER_VIDEO_FILES;
export const ACCEPTED_TYPES_STRING = ACCEPTED_MEDIA_TYPES.join(',');

export type MediaType = 'image' | 'video';

export function getMediaType(file: File): MediaType | null {
  if (ACCEPTED_IMAGE_TYPES.includes(file.type)) {
    return 'image';
  }
  if (ACCEPTED_VIDEO_TYPES.includes(file.type)) {
    return 'video';
  }
  return null;
}

export function validateImageFile(file: File): string | null {
  if (!ACCEPTED_IMAGE_TYPES.includes(file.type)) {
    return 'Invalid file type. Please upload a JPG, PNG, or WebP image.';
  }
  if (file.size > MAX_IMAGE_FILE_SIZE_BYTES) {
    return `File too large. Maximum size is ${MAX_IMAGE_FILE_SIZE_MB}MB.`;
  }
  return null;
}

function validateVideoFile(file: File): string | null {
  if (!ACCEPTED_VIDEO_TYPES.includes(file.type)) {
    return 'Invalid video type. Please upload an MP4 video.';
  }
  if (file.size > MAX_VIDEO_FILE_SIZE_BYTES) {
    return `Video too large. Maximum size is ${MAX_VIDEO_FILE_SIZE_MB}MB.`;
  }
  return null;
}

export function validateMediaFile(file: File): string | null {
  const mediaType = getMediaType(file);
  if (!mediaType) {
    return 'Invalid file type. Please upload JPG/PNG/WebP images or MP4 video.';
  }
  return mediaType === 'image' ? validateImageFile(file) : validateVideoFile(file);
}

export function validateMediaSelection(
  files: File[],
  existingMediaCount: number,
  existingVideoCount: number
): string | null {
  if (files.length + existingMediaCount > MAX_MEDIA_FILES) {
    return `You can upload up to ${MAX_MEDIA_FILES} files total.`;
  }

  const newVideoCount = files.filter((file) => getMediaType(file) === 'video').length;
  if (existingVideoCount + newVideoCount > MAX_VIDEO_FILES) {
    return `You can upload up to ${MAX_VIDEO_FILES} video${MAX_VIDEO_FILES === 1 ? '' : 's'}.`;
  }

  return null;
}

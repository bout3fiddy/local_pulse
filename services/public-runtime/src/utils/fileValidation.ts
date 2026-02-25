export const ACCEPTED_IMAGE_TYPES = ['image/jpeg', 'image/png', 'image/webp'] as const;
export const ACCEPTED_VIDEO_TYPES = ['video/mp4'] as const;
export const ACCEPTED_MEDIA_TYPES = [...ACCEPTED_IMAGE_TYPES, ...ACCEPTED_VIDEO_TYPES] as const;
export const MAX_IMAGE_FILE_SIZE_MB = 10;
export const MAX_VIDEO_FILE_SIZE_MB = 50;
export const MAX_IMAGE_FILE_SIZE_BYTES = MAX_IMAGE_FILE_SIZE_MB * 1024 * 1024;
export const MAX_VIDEO_FILE_SIZE_BYTES = MAX_VIDEO_FILE_SIZE_MB * 1024 * 1024;
export const MAX_MEDIA_FILES = 3;
export const MAX_VIDEO_FILES = 1;
export const ACCEPTED_TYPES_STRING = ACCEPTED_MEDIA_TYPES.join(',');

export type MediaType = 'image' | 'video';

export function getMediaType(file: File): MediaType | null {
  if (ACCEPTED_IMAGE_TYPES.includes(file.type as typeof ACCEPTED_IMAGE_TYPES[number])) {
    return 'image';
  }
  if (ACCEPTED_VIDEO_TYPES.includes(file.type as typeof ACCEPTED_VIDEO_TYPES[number])) {
    return 'video';
  }
  return null;
}

export function validateImageFile(file: File): string | null {
  if (!ACCEPTED_IMAGE_TYPES.includes(file.type as typeof ACCEPTED_IMAGE_TYPES[number])) {
    return 'Invalid file type. Please upload a JPG, PNG, or WebP image.';
  }
  if (file.size > MAX_IMAGE_FILE_SIZE_BYTES) {
    return `File too large. Maximum size is ${MAX_IMAGE_FILE_SIZE_MB}MB.`;
  }
  return null;
}

export function validateVideoFile(file: File): string | null {
  if (!ACCEPTED_VIDEO_TYPES.includes(file.type as typeof ACCEPTED_VIDEO_TYPES[number])) {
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

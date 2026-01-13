import type { UploadMediaItem, UploadMediaType, UploadState } from './types';

interface UploadImageOptions {
  previewErrorMessage?: string;
}

export interface ResolvedUploadMediaItem {
  blob: Blob | File;
  filename: string;
  mediaType: UploadMediaType;
  sortOrder: number;
}

export interface ResolvedUploadMedia {
  primary: ResolvedUploadMediaItem;
  additional: ResolvedUploadMediaItem[];
}

function resolvePrimaryMedia(state: UploadState): UploadMediaItem | null {
  if (state.primaryMediaId) {
    const found = state.media.find((item) => item.id === state.primaryMediaId);
    if (found) return found;
  }
  return state.media.find((item) => item.isPrimary) ?? state.media[0] ?? null;
}

async function resolveMediaBlob(
  media: UploadMediaItem,
  options: UploadImageOptions = {}
): Promise<Blob | File> {
  if (media.file) {
    return media.file;
  }
  if (media.previewUrl) {
    const response = await fetch(media.previewUrl);
    if (!response.ok) {
      const message = options.previewErrorMessage ?? 'Failed to fetch draft media';
      throw new Error(message);
    }
    return response.blob();
  }
  throw new Error('No media to upload');
}

function resolveFilename(media: UploadMediaItem, fallback: string): string {
  if (media.file?.name) return media.file.name;
  if (media.storagePath) return media.storagePath.split('/').pop() ?? fallback;
  return fallback;
}

export async function resolveUploadMedia(
  state: UploadState,
  options: UploadImageOptions = {}
): Promise<ResolvedUploadMedia> {
  const primaryMedia = resolvePrimaryMedia(state);
  if (!primaryMedia) {
    throw new Error('No media to upload');
  }

  let primaryBlob: Blob | File = await resolveMediaBlob(primaryMedia, options);
  if (primaryMedia.mediaType === 'image' && state.croppedBlob) {
    primaryBlob = state.croppedBlob;
  }

  const primary: ResolvedUploadMediaItem = {
    blob: primaryBlob,
    filename: resolveFilename(primaryMedia, 'poster'),
    mediaType: primaryMedia.mediaType,
    sortOrder: primaryMedia.sortOrder,
  };

  const additionalItems = state.media.filter((item) => item.id !== primaryMedia.id);
  const additional: ResolvedUploadMediaItem[] = [];

  for (const item of additionalItems) {
    const blob = await resolveMediaBlob(item, options);
    additional.push({
      blob,
      filename: resolveFilename(item, 'media'),
      mediaType: item.mediaType,
      sortOrder: item.sortOrder,
    });
  }

  return { primary, additional };
}

export function buildUploadFormData(
  state: UploadState,
  resolved: ResolvedUploadMedia,
  draftId?: string
): FormData {
  const formData = new FormData();
  formData.append('file', resolved.primary.blob, resolved.primary.filename);
  formData.append('primary_media_type', resolved.primary.mediaType);
  formData.append('primary_sort_order', String(resolved.primary.sortOrder));

  if (resolved.additional.length > 0) {
    const mediaTypes = resolved.additional.map((item) => item.mediaType);
    const mediaOrder = resolved.additional.map((item) => item.sortOrder);
    resolved.additional.forEach((item) => {
      formData.append('media_files', item.blob, item.filename);
    });
    formData.append('media_types', JSON.stringify(mediaTypes));
    formData.append('media_order', JSON.stringify(mediaOrder));
  }

  if (state.urls.length > 0) {
    formData.append('user_provided_urls', JSON.stringify(state.urls));
  }
  if (state.ticketUrl) {
    formData.append('ticketing_url', state.ticketUrl);
  }
  if (state.locationHint) {
    formData.append('location_hint', state.locationHint);
  }
  if (state.venuePlaceId) {
    formData.append('venue_place_id', state.venuePlaceId);
  }
  if (state.extraContext) {
    formData.append('extra_context', state.extraContext);
  }
  if (draftId) {
    formData.append('draft_id', draftId);
  }

  return formData;
}

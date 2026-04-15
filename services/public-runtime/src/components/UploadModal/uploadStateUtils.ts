import type { DraftMedia } from '@/lib/api/drafts';
import { fetchDraftMedia } from '@/lib/api/drafts';
import { revokeObjectUrl } from '@/utils/objectUrl';
import { getMediaType } from '@/utils/fileValidation';
import type { UploadMediaItem, UploadState } from './types';

const createMediaId = () =>
  typeof crypto !== 'undefined' && 'randomUUID' in crypto
    ? crypto.randomUUID()
    : `media-${Date.now()}-${Math.random().toString(16).slice(2)}`;

export const buildMediaItem = (file: File, sortOrder: number): UploadMediaItem => ({
  id: createMediaId(),
  file,
  previewUrl: URL.createObjectURL(file),
  storagePath: null,
  mediaType: getMediaType(file) ?? 'image',
  sortOrder,
  isPrimary: false,
  draftMediaId: null,
});

export const mapDraftMediaItems = (draftMedia: DraftMedia[]): UploadMediaItem[] =>
  [...draftMedia]
    .sort((a, b) => a.sort_order - b.sort_order)
    .map((item, index) => ({
      id: item.id,
      file: null,
      previewUrl: item.preview_url || item.media_url || null,
      storagePath: item.storage_path,
      mediaType: item.media_type,
      sortOrder: item.sort_order ?? index,
      isPrimary: item.is_primary,
      draftMediaId: item.id,
    }));

export const revokeMediaPreview = (media: UploadMediaItem) => {
  if (media.previewUrl?.startsWith('blob:')) {
    revokeObjectUrl(media.previewUrl);
  }
};

const resolvePrimaryMedia = (media: UploadMediaItem[], primaryMediaId: string | null) => {
  if (primaryMediaId) {
    const found = media.find((item) => item.id === primaryMediaId);
    if (found) return found;
  }
  return media.find((item) => item.isPrimary) ?? media[0] ?? null;
};

const buildPrimaryState = (
  media: UploadMediaItem[],
  primaryMediaId: string | null
): Pick<UploadState, 'primaryMediaId' | 'file' | 'previewUrl' | 'imageStoragePath'> => {
  const primary = resolvePrimaryMedia(media, primaryMediaId);
  return {
    primaryMediaId: primary?.id ?? null,
    file: primary?.file ?? null,
    previewUrl: primary?.previewUrl ?? null,
    imageStoragePath: primary && primary.mediaType === 'image' ? primary.storagePath : null,
  };
};

export const syncMediaState = (media: UploadMediaItem[], primaryMediaId: string | null) => {
  const primary = resolvePrimaryMedia(media, primaryMediaId);
  const updatedMedia = media.map((item, index) => ({
    ...item,
    sortOrder: index,
    isPrimary: primary ? item.id === primary.id : false,
  }));
  const nextPrimaryId = primary?.id ?? null;
  const primaryState = buildPrimaryState(updatedMedia, nextPrimaryId);
  return { updatedMedia, primaryState, nextPrimaryId };
};

/**
 * Load media items for a draft from the multi-media endpoint.
 *
 * Returns an empty array when the endpoint returns nothing or fails.
 */
export async function loadDraftMedia(draftId: string): Promise<UploadMediaItem[]> {
  try {
    const draftMedia = await fetchDraftMedia(draftId);
    return mapDraftMediaItems(draftMedia);
  } catch (err) {
    console.warn('Draft media fetch failed:', err);
    return [];
  }
}

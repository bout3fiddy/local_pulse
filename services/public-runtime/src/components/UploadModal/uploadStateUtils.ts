import type { Draft, DraftMedia } from '@/lib/api/drafts';
import { fetchDraftMedia, getDraftImageUrl } from '@/lib/api/drafts';
import { revokeObjectUrl } from '@/utils/objectUrl';
import { getMediaType } from '@/utils/fileValidation';
import type { UploadMediaItem, UploadState } from './types';

export const createMediaId = () =>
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

export const buildLegacyDraftMediaItem = (
  imageStoragePath: string,
  previewUrl: string
): UploadMediaItem => ({
  id: createMediaId(),
  file: null,
  previewUrl,
  storagePath: imageStoragePath,
  mediaType: 'image',
  sortOrder: 0,
  isPrimary: true,
  draftMediaId: null,
});

export const revokeMediaPreview = (media: UploadMediaItem) => {
  if (media.previewUrl?.startsWith('blob:')) {
    revokeObjectUrl(media.previewUrl);
  }
};

export const resolvePrimaryMedia = (media: UploadMediaItem[], primaryMediaId: string | null) => {
  if (primaryMediaId) {
    const found = media.find((item) => item.id === primaryMediaId);
    if (found) return found;
  }
  return media.find((item) => item.isPrimary) ?? media[0] ?? null;
};

export const buildPrimaryState = (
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

/**
 * Parse URLs from unknown input, handling edge cases where backend returns
 * a JSON string instead of an array.
 */
export function parseUrlsFromBackend(urls: unknown): string[] {
  if (!urls) return [];

  if (Array.isArray(urls)) {
    return urls.filter((url): url is string => typeof url === 'string' && url.trim().length > 0);
  }

  if (typeof urls === 'string') {
    const trimmed = urls.trim();
    if (!trimmed || trimmed === '[]') return [];

    try {
      const parsed = JSON.parse(trimmed);
      if (Array.isArray(parsed)) {
        return parsed.filter(
          (url): url is string => typeof url === 'string' && url.trim().length > 0
        );
      }
    } catch {
      // Not valid JSON - could be a single URL.
      if (!trimmed.startsWith('[') && trimmed.length > 0) {
        return [trimmed];
      }
    }
  }

  return [];
}

export function buildDraftState(
  draft: Draft,
  media: UploadMediaItem[],
  initialState: UploadState
): UploadState {
  const primaryState = buildPrimaryState(media, null);
  return {
    ...initialState,
    ...primaryState,
    media,
    urls: parseUrlsFromBackend(draft.urls),
    ticketUrl: draft.ticket_url ?? '',
    locationHint: draft.location_hint ?? '',
    venuePlaceId: null,
    extraContext: draft.extra_context ?? '',
    draftId: draft.id,
    draftStatus: draft.status ?? null,
    draftError: draft.error_message ?? null,
    draftMetadata: draft.metadata ?? null,
  };
}

export function findNextReviewDraftId(drafts: Draft[], excludedDraftId: string): string | null {
  return drafts.find((draft) => draft.id !== excludedDraftId && draft.status === 'ready')?.id ?? null;
}

/**
 * Load media items for a draft, falling back to the legacy single-image
 * path when the multi-media endpoint returns nothing.
 *
 * Returns an empty array when neither source yields media.
 */
export async function loadDraftMedia(
  draftId: string,
  draft: Pick<Draft, 'image_storage_path'>
): Promise<UploadMediaItem[]> {
  let mediaItems: UploadMediaItem[] = [];

  try {
    const draftMedia = await fetchDraftMedia(draftId);
    mediaItems = mapDraftMediaItems(draftMedia);
  } catch (err) {
    console.warn('Draft media fetch failed, falling back to legacy image path:', err);
  }

  if (mediaItems.length === 0 && draft.image_storage_path) {
    try {
      const previewUrl = await getDraftImageUrl(draftId);
      mediaItems = [buildLegacyDraftMediaItem(draft.image_storage_path, previewUrl)];
    } catch (err) {
      console.warn('Draft image URL fetch failed, continuing without preview:', err);
    }
  }

  return mediaItems;
}

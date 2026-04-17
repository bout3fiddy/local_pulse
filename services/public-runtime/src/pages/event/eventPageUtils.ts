/**
 * Pure, page-scoped helpers used by `EventPage` and its extracted
 * hook / view modules. Keep these leaf-level (no imports from neighbouring
 * `EventPage*` files) to avoid cycles as the decomposition grows.
 */

import type { useParams } from '@solidjs/router';
import type {
  EventDetail,
  PosterMedia,
} from '@localpulse/api-contracts';
import type { UploadMediaItem } from '@/components/UploadModal/types';
import type { MediaItem } from '@/components/MediaEditModal/useMediaEditState';
import { POSTER_URL_SEED_PREFIX } from '@/components/MediaEditModal/useMediaEditState';
import { normalizeRichTextParagraph } from './richText';
import { formatShortDate as formatShortDateUtil } from '@/utils/date';

/**
 * Wrapper around `formatShortDate` that returns `null` for empty output so
 * callers can use `<Show when={formatShortDateOrNull(x)}>` guards instead of
 * checking for empty strings.
 */
export function formatShortDateOrNull(datetime: string | null): string | null {
  if (!datetime) return null;
  const result = formatShortDateUtil(datetime);
  return result || null;
}

/**
 * Build a Google Maps search URL from a venue name plus optional city. Used
 * when the event payload does not carry an explicit `venue_maps_url`.
 */
export function buildGoogleMapsSearchUrl(
  venueName: string,
  city?: string | null,
): string {
  const q = city ? `${venueName}, ${city}` : venueName;
  return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(q)}`;
}

/**
 * Return every display-worthy paragraph of an event's description. Callers
 * split at index 0/1 themselves: paragraph[0] lives in the hero, paragraph[1+]
 * lives in the "About this event" section.
 */
export function extractAboutParagraphs(detail: EventDetail): string[] {
  const paragraphs: string[] = [];

  if (detail.event.description) {
    paragraphs.push(normalizeRichTextParagraph(detail.event.description));
  }
  if (detail.event.description_paragraphs) {
    for (const p of detail.event.description_paragraphs) {
      if (p && p.trim()) paragraphs.push(normalizeRichTextParagraph(p));
    }
  }
  return paragraphs;
}

/**
 * Take the top six non-empty tags for a hero-display tag row.
 */
export function collectEventTags(detail: EventDetail): string[] {
  const tags = detail.event.tags ?? [];
  return tags.filter((t) => !!t).slice(0, 6);
}

/**
 * Adapt the `MediaEditModal` internal shape (`MediaItem`) to the
 * `UploadMediaItem` shape that `MediaThumbnailGallery` expects.
 */
export function mediaItemToUpload(m: MediaItem): UploadMediaItem {
  return {
    id: m.id,
    file: null,
    previewUrl: m.src,
    storagePath: null,
    mediaType: m.media_type,
    sortOrder: m.sort_order,
    isPrimary: m.is_primary,
    draftMediaId: null,
  };
}

/**
 * Synthesise a `PosterMedia` seed from a poster's top-level `poster_url`,
 * for legacy events that pre-date the `poster_media` collection. Returns
 * `null` when there is no URL or poster_id to seed from.
 */
export function buildPosterMediaSeed(args: {
  posterId: string | null;
  posterUrl: string;
  existingMedia: PosterMedia[];
}): PosterMedia | null {
  if (!args.posterUrl || !args.posterId) return null;
  return {
    id: `${POSTER_URL_SEED_PREFIX}original`,
    poster_id: args.posterId,
    media_type: 'image' as const,
    sort_order: -1,
    is_primary: !args.existingMedia.some((m) => m.is_primary),
    width: null,
    height: null,
    duration_seconds: null,
    media_url: args.posterUrl,
    preview_url: null,
  };
}

/** Route-level helper: the poster-preview flow keys off `params.posterId`. */
export function isEventPreviewMode(
  params: ReturnType<typeof useParams<{ posterId?: string }>>,
): boolean {
  return !!params.posterId;
}

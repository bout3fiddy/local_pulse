/**
 * Pure, page-scoped helpers used by `EventPage`.
 */

import type { EventDetail, PosterMedia } from '@localpulse/api-contracts';
import { normalizeRichTextParagraph } from './richText';
import { formatShortDate as formatShortDateUtil } from '@/utils/date';

const POSTER_URL_SEED_PREFIX = 'poster-url-seed:';

export function formatShortDateOrNull(datetime: string | null): string | null {
  if (!datetime) return null;
  const result = formatShortDateUtil(datetime);
  return result || null;
}

export function buildGoogleMapsSearchUrl(
  venueName: string,
  city?: string | null,
): string {
  const q = city ? `${venueName}, ${city}` : venueName;
  return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(q)}`;
}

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

export function collectEventTags(detail: EventDetail): string[] {
  const tags = detail.event.tags ?? [];
  return tags.filter((t) => !!t).slice(0, 6);
}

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

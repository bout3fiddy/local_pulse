/**
 * Pure, page-scoped helpers used by `EventPage`.
 */

import type { EventDetail, PosterMedia } from '@localpulse/api-contracts';
import { formatVenueLine } from '@/pages/catalog/catalogTimeUtils';
import { normalizeRichTextParagraph } from './richText';

const POSTER_URL_SEED_PREFIX = 'poster-url-seed:';

export function buildGoogleMapsSearchUrl(
  venueName: string,
  city?: string | null,
): string {
  const q = city ? `${venueName}, ${city}` : venueName;
  return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(q)}`;
}

export function extractAboutParagraphs(detail: EventDetail): string[] {
  const paragraphs: string[] = [];

  if (detail.event.description && detail.event.description.trim()) {
    paragraphs.push(normalizeRichTextParagraph(detail.event.description));
  }
  if (detail.event.description_paragraphs) {
    for (const p of detail.event.description_paragraphs) {
      if (p && p.trim()) paragraphs.push(normalizeRichTextParagraph(p));
    }
  }
  return paragraphs;
}

function normalizeForCompare(value: string): string {
  return value.replace(/_/g, ' ').trim().toLowerCase();
}

export function collectEventTags(detail: EventDetail): string[] {
  const rawTags = detail.event.tags ?? [];
  const kindNormalized = detail.event.event_type
    ? normalizeForCompare(detail.event.event_type)
    : null;

  const seen = new Set<string>();
  const out: string[] = [];

  for (const raw of rawTags) {
    if (!raw) continue;
    const trimmed = raw.trim();
    if (!trimmed) continue;
    const key = normalizeForCompare(trimmed);
    if (kindNormalized && key === kindNormalized) continue;
    if (seen.has(key)) continue;
    seen.add(key);
    out.push(trimmed);
    if (out.length >= 6) break;
  }

  return out;
}

export function extractHostname(url: string | null | undefined): string | null {
  if (!url) return null;
  try {
    return new URL(url).hostname.replace(/^www\./i, '');
  } catch {
    return null;
  }
}

export function splitVenueDisplay(
  venueName: string | null | undefined,
  city: string | null | undefined,
): { linkText: string | null; suffix: string } {
  const trimmedVenue = venueName?.trim() ?? '';
  const fullLine = formatVenueLine(venueName, city);
  if (!fullLine) return { linkText: null, suffix: '' };
  if (!trimmedVenue) return { linkText: null, suffix: fullLine };
  const suffix = fullLine.startsWith(trimmedVenue)
    ? fullLine.slice(trimmedVenue.length)
    : '';
  return { linkText: trimmedVenue, suffix };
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

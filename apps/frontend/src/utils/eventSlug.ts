import type { EventSummary } from '@/types/event';

const DEFAULT_SLUG_MAX_LENGTH = 50;
const COMBINING_MARKS_REGEX = /\p{M}/gu;
const NON_SLUG_CHARS_REGEX = /[^\p{L}\p{N}_-]+/gu;
const SEPARATOR_REGEX = /[\s_\-\u2013\u2014]+/g;
const MULTI_DASH_REGEX = /-+/g;
const TRIM_DASH_REGEX = /^-+|-+$/g;
const SLUG_POSTER_SEPARATOR = '--';

export function createSlug(text: string, maxLength: number = DEFAULT_SLUG_MAX_LENGTH): string {
  if (!text) return '';

  let normalized = text.normalize('NFC').toLowerCase();
  const decomposed = normalized.normalize('NFKD');
  const asciiAttempt = decomposed.replace(/[^\x00-\x7F]/g, '');

  if (asciiAttempt.length >= normalized.length * 0.5) {
    normalized = asciiAttempt;
  } else {
    normalized = decomposed.replace(COMBINING_MARKS_REGEX, '');
  }

  normalized = normalized.replace(SEPARATOR_REGEX, '-');
  normalized = normalized.replace(NON_SLUG_CHARS_REGEX, '');
  normalized = normalized.replace(MULTI_DASH_REGEX, '-').replace(TRIM_DASH_REGEX, '');

  if (normalized.length > maxLength) {
    normalized = normalized.slice(0, maxLength).replace(/-+$/g, '');
  }

  return normalized;
}

export function createEventSlug(event: EventSummary): string {
  const titleSlug = createSlug(event.title);
  if (!titleSlug) return event.poster_id;

  const citySlug = event.venue_city ? createSlug(event.venue_city) : null;
  const prefix = citySlug ? `${citySlug}-${titleSlug}` : titleSlug;
  return `${prefix}${SLUG_POSTER_SEPARATOR}${event.poster_id}`;
}

export function updateUrlHash(slug: string | null): void {
  const currentPath = window.location.pathname + window.location.search;
  const newUrl = slug ? `${currentPath}#${slug}` : currentPath;

  if (window.location.hash !== (slug ? `#${slug}` : '')) {
    history.replaceState(null, '', newUrl);
  }
}

export function getUrlHash(): string {
  return window.location.hash.slice(1);
}

export function findEventBySlug(
  events: EventSummary[],
  slug: string
): EventSummary | null {
  if (!slug) return null;
  const separatorIndex = slug.lastIndexOf(SLUG_POSTER_SEPARATOR);
  const posterId =
    separatorIndex === -1
      ? slug
      : slug.slice(separatorIndex + SLUG_POSTER_SEPARATOR.length);

  if (!posterId) return null;
  return events.find((event) => event.poster_id === posterId) ?? null;
}

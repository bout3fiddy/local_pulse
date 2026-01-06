import type { EventSummary } from '@/types/event';
import type { UserPoster } from '@/lib/api/events';

const UNTITLED_EVENT_TITLE = 'Untitled';
const EMPTY_POSTER_URL = '';
const DEFAULT_SLUG_MAX_LENGTH = 50;
const DATE_ONLY_PATTERN = /^\d{4}-\d{2}-\d{2}$/;
const HTML_ENTITY_PATTERN = /&[a-zA-Z0-9#]+;/;
let htmlParser: DOMParser | null = null;
const COMBINING_MARKS_REGEX = /\p{M}/gu;
const NON_SLUG_CHARS_REGEX = /[^\p{L}\p{N}_-]+/gu;
const SEPARATOR_REGEX = /[\s_\-–—]+/g;
const MULTI_DASH_REGEX = /-+/g;
const TRIM_DASH_REGEX = /^-+|-+$/g;
const SLUG_POSTER_SEPARATOR = '--';

const DEFAULT_EVENT_SUMMARY_FIELDS = {
  schedule: null,
  event_datetime: null,
  event_datetimes: null,
  location: null,
  venue_name: null,
  venue_city: null,
  venue_maps_url: null,
  performers: null,
  genres: null,
  pricing: null,
  overall_theme: null,
  atmosphere: null,
  atmosphere_tags: null,
  event_type: null,
  is_recurring: false,
  recurrence_pattern: null,
  is_multi_day: false,
  is_series_instance: false,
  series_name: null,
  is_rejected: false,
  rejection_reason: null,
  rejection_details: null,
  published: true,
} satisfies Omit<EventSummary, 'poster_id' | 'title' | 'poster_url'>;

export function createEventSummaryFallback(input: {
  posterId: string;
  title?: string | null;
  posterUrl?: string | null;
  eventDate?: string | null;
  venueName?: string | null;
  venueCity?: string | null;
  published?: boolean;
}): EventSummary {
  const trimmedTitle = input.title?.trim();
  return {
    ...DEFAULT_EVENT_SUMMARY_FIELDS,
    poster_id: input.posterId,
    title: trimmedTitle && trimmedTitle.length > 0 ? trimmedTitle : UNTITLED_EVENT_TITLE,
    poster_url: input.posterUrl ?? EMPTY_POSTER_URL,
    event_datetime: input.eventDate ?? null,
    venue_name: input.venueName ?? null,
    venue_city: input.venueCity ?? null,
    published: input.published ?? true,
  };
}

export function createEventSummaryFromUserPoster(poster: UserPoster): EventSummary {
  return createEventSummaryFallback({
    posterId: poster.poster_id,
    title: poster.title,
    posterUrl: poster.poster_url,
    eventDate: poster.event_date,
    venueName: poster.venue_name,
    venueCity: poster.venue_city,
  });
}

export function getDisplayLocation(event: EventSummary): string | null {
  if (event.venue_city) return decodeHtmlEntities(event.venue_city).toUpperCase();
  if (event.venue_name) return decodeHtmlEntities(event.venue_name).toUpperCase();
  if (event.location) {
    const parts = decodeHtmlEntities(event.location).split(',');
    const city = parts.length > 1 ? parts[parts.length - 1].trim() : parts[0].trim();
    return city.toUpperCase();
  }
  return null;
}

export function getEventLocationLine(event: EventSummary): string | null {
  if (event.venue_name && event.venue_city) {
    return `${decodeHtmlEntities(event.venue_name)}, ${decodeHtmlEntities(event.venue_city)}`;
  }
  if (event.venue_name) return decodeHtmlEntities(event.venue_name);
  if (event.venue_city) return decodeHtmlEntities(event.venue_city);
  if (event.location) return decodeHtmlEntities(event.location);
  return null;
}

function decodeHtmlEntities(value: string): string {
  if (!HTML_ENTITY_PATTERN.test(value)) return value;
  if (!htmlParser) {
    htmlParser = new DOMParser();
  }
  const decoded = htmlParser.parseFromString(value, 'text/html').documentElement.textContent;
  return decoded ?? value;
}

export function getEventType(event: EventSummary): string | null {
  return event.event_type || null;
}

export function formatEventType(eventType: string | null | undefined): string | null {
  if (!eventType) return null;
  return eventType
    .split('_')
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(' ');
}

export function getEventAccentColor(event: EventSummary): string {
  return getAccentColor(getEventType(event));
}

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

const ACCENT_PALETTE = [
  'var(--color-accent-cyan)',
  'var(--color-palette-teal)',
  'var(--color-palette-green)',
  'var(--color-palette-amber)',
  'var(--color-palette-orange)',
  'var(--color-palette-rose)',
  'var(--color-palette-pink)',
  'var(--color-palette-sky)',
  'var(--color-palette-lime)',
  'var(--color-palette-violet)',
  'var(--color-palette-indigo)',
  'var(--color-palette-emerald)',
  'var(--color-palette-fuchsia)',
  'var(--color-palette-blue)',
] as const;

export function getAccentColor(eventType: string | null): string {
  if (!eventType) return 'var(--color-accent-cyan)';

  const normalized = eventType.toLowerCase().trim();
  const hash = normalized.split('').reduce(
    (acc, char) => ((acc << 5) - acc + char.charCodeAt(0)) | 0,
    0
  );
  const index = Math.abs(hash) % ACCENT_PALETTE.length;
  return ACCENT_PALETTE[index];
}

function parseLocalDate(value: string): Date | null {
  if (!value) return null;

  if (DATE_ONLY_PATTERN.test(value)) {
    const [year, month, day] = value.split('-').map((part) => Number(part));
    return new Date(year, month - 1, day);
  }

  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return null;
  return new Date(parsed.getFullYear(), parsed.getMonth(), parsed.getDate());
}

function collectEventDates(event: EventSummary): Date[] {
  const dates: Date[] = [];
  if (event.event_datetime) {
    const parsed = parseLocalDate(event.event_datetime);
    if (parsed) dates.push(parsed);
  }
  if (event.event_datetimes) {
    event.event_datetimes.forEach((date) => {
      const parsed = parseLocalDate(date);
      if (parsed) dates.push(parsed);
    });
  }
  return dates;
}

export function isEventUpcoming(
  event: EventSummary,
  referenceDate: Date = new Date()
): boolean {
  const today = new Date(
    referenceDate.getFullYear(),
    referenceDate.getMonth(),
    referenceDate.getDate()
  );

  const dates = collectEventDates(event);
  if (dates.length === 0) return false;
  return dates.some((date) => date >= today);
}

export function filterUpcomingEvents(
  events: EventSummary[],
  referenceDate: Date = new Date()
): EventSummary[] {
  return events.filter((event) => isEventUpcoming(event, referenceDate));
}

export function pickRandomEvents(
  events: EventSummary[],
  count: number,
  randomSource: () => number = Math.random
): EventSummary[] {
  if (count <= 0 || events.length === 0) return [];

  const shuffled = [...events];
  for (let i = shuffled.length - 1; i > 0; i -= 1) {
    const j = Math.floor(randomSource() * (i + 1));
    [shuffled[i], shuffled[j]] = [shuffled[j], shuffled[i]];
  }

  return shuffled.slice(0, count);
}

export function getEarliestEventDate(event: EventSummary): Date | null {
  const dates = collectEventDates(event);
  if (dates.length === 0) return null;
  return dates.reduce((earliest, date) => (date < earliest ? date : earliest));
}

export function sortEventsByDate(events: EventSummary[]): EventSummary[] {
  return [...events].sort((a, b) => {
    const dateA = getEarliestEventDate(a);
    const dateB = getEarliestEventDate(b);

    if (!dateA && !dateB) return 0;
    if (!dateA) return 1;
    if (!dateB) return -1;

    return dateA.getTime() - dateB.getTime();
  });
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

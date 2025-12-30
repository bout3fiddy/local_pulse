import type { EventSummary, VisionContext } from '@/types/event';
import type { UserPoster } from '@/lib/api/events';

const UNTITLED_EVENT_TITLE = 'Untitled';
const EMPTY_POSTER_URL = '';

const DEFAULT_EVENT_SUMMARY_FIELDS = {
  schedule: null,
  event_datetime: null,
  event_datetimes: null,
  location: null,
  venue_name: null,
  venue_city: null,
  performers: null,
  overall_theme: null,
  atmosphere: null,
  atmosphere_tags: null,
  vision_context: null,
  is_recurring: false,
  recurrence_pattern: null,
  is_multi_day: false,
  is_series_instance: false,
  series_name: null,
  is_rejected: false,
  rejection_reason: null,
  rejection_details: null,
} satisfies Omit<EventSummary, 'poster_id' | 'title' | 'poster_url'>;

export function createEventSummaryFallback(input: {
  posterId: string;
  title?: string | null;
  posterUrl?: string | null;
  eventDate?: string | null;
  venueName?: string | null;
}): EventSummary {
  const trimmedTitle = input.title?.trim();
  return {
    ...DEFAULT_EVENT_SUMMARY_FIELDS,
    poster_id: input.posterId,
    title: trimmedTitle && trimmedTitle.length > 0 ? trimmedTitle : UNTITLED_EVENT_TITLE,
    poster_url: input.posterUrl ?? EMPTY_POSTER_URL,
    event_datetime: input.eventDate ?? null,
    venue_name: input.venueName ?? null,
  };
}

export function createEventSummaryFromUserPoster(poster: UserPoster): EventSummary {
  return createEventSummaryFallback({
    posterId: poster.poster_id,
    title: poster.title,
    posterUrl: poster.poster_url,
    eventDate: poster.event_date,
    venueName: poster.venue_name,
  });
}

export function getDisplayLocation(event: EventSummary): string | null {
  if (event.venue_city) return event.venue_city.toUpperCase();
  if (event.venue_name) return event.venue_name.toUpperCase();
  if (event.location) {
    const parts = event.location.split(',');
    const city = parts.length > 1 ? parts[parts.length - 1].trim() : parts[0].trim();
    return city.toUpperCase();
  }
  return null;
}

export function getEventType(event: EventSummary): string | null {
  return event.vision_context?.event_type || event.overall_theme || null;
}

export function createSlug(text: string, maxLength: number = 50): string {
  if (!text) return '';
  return text
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, maxLength);
}

export function stripTitleFromMarkdown(markdown: string): string {
  return markdown.replace(/^#\s+.+$/m, '').trim();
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

export function createEventSlug(event: EventSummary): string {
  const titleSlug = createSlug(event.title);
  if (!titleSlug) return event.poster_id;

  const citySlug = event.venue_city ? createSlug(event.venue_city) : null;
  return citySlug ? `${citySlug}-${titleSlug}` : titleSlug;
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

  return events.find((event) => createEventSlug(event) === slug) ?? null;
}

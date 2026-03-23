import type { EventDetail, EventSummary } from '@/types/event';
import type { UserPoster } from '@/lib/api/events';

const UNTITLED_EVENT_TITLE = 'Untitled';
const EMPTY_POSTER_URL = '';
const DATE_ONLY_PATTERN = /^\d{4}-\d{2}-\d{2}$/;
const HTML_ENTITY_PATTERN = /&[a-zA-Z0-9#]+;/;
export const MS_IN_DAY = 24 * 60 * 60 * 1000;
let htmlParser: DOMParser | null = null;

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
  poster_media: [],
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
    published: poster.published ?? true,
  });
}

export function createEventSummaryFromDetail(
  detail: EventDetail,
  options?: { published?: boolean }
): EventSummary {
  const title = detail.event.title?.trim() || UNTITLED_EVENT_TITLE;
  const venueCity = detail.venue?.google_places?.city ?? null;
  const venueMapsUrl = detail.venue?.google_places?.google_maps_uri ?? null;

  return {
    ...DEFAULT_EVENT_SUMMARY_FIELDS,
    poster_id: detail.poster.poster_id,
    title,
    schedule: detail.event.schedule ?? null,
    event_datetime: detail.event.event_datetime ?? null,
    event_datetimes: detail.event.event_datetimes ?? null,
    location: detail.event.location ?? null,
    venue_name: detail.venue?.name ?? null,
    venue_city: venueCity,
    venue_maps_url: venueMapsUrl,
    performers: detail.event.performers ?? null,
    genres: detail.event.genres ?? null,
    pricing: (detail.event.pricing ?? null) as EventSummary['pricing'],
    overall_theme: detail.poster.overall_theme ?? null,
    atmosphere: detail.poster.atmosphere ?? null,
    atmosphere_tags: detail.poster.atmosphere_tags ?? null,
    event_type: null,
    poster_url: detail.poster_url,
    poster_media: detail.poster_media ?? [],
    is_recurring: detail.event.is_recurring ?? false,
    recurrence_pattern: detail.event.recurrence_pattern ?? null,
    is_multi_day: detail.event.is_multi_day ?? false,
    is_series_instance: detail.event.is_series_instance ?? false,
    series_name: detail.event.series_name ?? null,
    is_rejected: false,
    rejection_reason: null,
    rejection_details: null,
    published: options?.published ?? true,
  };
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

export interface EventDatePoint {
  isDateOnly: boolean;
  startMs: number;
  endExclusiveMs: number;
}

function parseDateOnlyToUtcMs(value: string): number | null {
  const [year, month, day] = value.split('-').map((part) => Number(part));
  if (!Number.isFinite(year) || !Number.isFinite(month) || !Number.isFinite(day)) return null;

  const utcMs = Date.UTC(year, month - 1, day);
  const parsed = new Date(utcMs);
  if (
    parsed.getUTCFullYear() !== year ||
    parsed.getUTCMonth() !== month - 1 ||
    parsed.getUTCDate() !== day
  ) {
    return null;
  }

  return utcMs;
}

function parseEventDatePoint(value: string): EventDatePoint | null {
  if (!value) return null;

  if (DATE_ONLY_PATTERN.test(value)) {
    const startMs = parseDateOnlyToUtcMs(value);
    if (startMs === null) return null;
    return {
      isDateOnly: true,
      startMs,
      endExclusiveMs: startMs + MS_IN_DAY,
    };
  }

  const parsed = new Date(value);
  const startMs = parsed.getTime();
  if (Number.isNaN(startMs)) return null;
  return {
    isDateOnly: false,
    startMs,
    endExclusiveMs: startMs,
  };
}

export function collectEventDatePoints(event: EventSummary): EventDatePoint[] {
  const dates: EventDatePoint[] = [];
  if (event.event_datetime) {
    const parsed = parseEventDatePoint(event.event_datetime);
    if (parsed) dates.push(parsed);
  }
  if (event.event_datetimes) {
    event.event_datetimes.forEach((date) => {
      const parsed = parseEventDatePoint(date);
      if (parsed) dates.push(parsed);
    });
  }
  return dates;
}

function isDatePointUpcoming(point: EventDatePoint, referenceMs: number): boolean {
  if (point.isDateOnly) {
    return referenceMs < point.endExclusiveMs;
  }

  // Keep "today" events visible in the upcoming list.
  return referenceMs < getEndOfUtcDay(point.startMs);
}

function isDatePointPast(point: EventDatePoint, referenceMs: number): boolean {
  if (point.isDateOnly) {
    return referenceMs >= point.endExclusiveMs;
  }

  return referenceMs >= getEndOfUtcDay(point.startMs);
}

export function isEventUpcoming(
  event: EventSummary,
  referenceDate: Date = new Date()
): boolean {
  const referenceMs = referenceDate.getTime();
  const dates = collectEventDatePoints(event);
  if (dates.length === 0) return false;
  return dates.some((date) => isDatePointUpcoming(date, referenceMs));
}

export function isEventPast(
  event: EventSummary,
  referenceDate: Date = new Date()
): boolean {
  const referenceMs = referenceDate.getTime();
  const dates = collectEventDatePoints(event);
  if (dates.length === 0) return false;
  return dates.every((date) => isDatePointPast(date, referenceMs));
}

function getEndOfUtcDay(ms: number): number {
  const d = new Date(ms);
  return Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate() + 1);
}

function isDatePointToday(point: EventDatePoint, referenceMs: number): boolean {
  if (point.isDateOnly) {
    return referenceMs >= point.startMs && referenceMs < point.endExclusiveMs;
  }
  // Timed event: live from start until end of that UTC day (midnight)
  return referenceMs >= point.startMs && referenceMs < getEndOfUtcDay(point.startMs);
}

export function isEventToday(
  event: EventSummary,
  referenceDate: Date = new Date()
): boolean {
  const referenceMs = referenceDate.getTime();
  const dates = collectEventDatePoints(event);
  if (dates.length === 0) return false;
  return dates.some((date) => isDatePointToday(date, referenceMs));
}

export function getNextTodayTransitionMs(
  event: EventSummary,
  referenceDate: Date = new Date()
): number | null {
  const referenceMs = referenceDate.getTime();
  const dates = collectEventDatePoints(event);
  if (dates.length === 0) return null;

  let nearest: number | null = null;
  for (const point of dates) {
    const endMs = point.isDateOnly ? point.endExclusiveMs : getEndOfUtcDay(point.startMs);
    const candidates = [point.startMs, endMs];
    for (const t of candidates) {
      if (t > referenceMs && (nearest === null || t < nearest)) {
        nearest = t;
      }
    }
  }
  return nearest;
}

export function filterUpcomingEvents(
  events: EventSummary[],
  referenceDate: Date = new Date()
): EventSummary[] {
  return events.filter((event) => isEventUpcoming(event, referenceDate));
}

export function filterPastEvents(
  events: EventSummary[],
  referenceDate: Date = new Date()
): EventSummary[] {
  return events.filter((event) => isEventPast(event, referenceDate));
}

function isDatePointWeekend(point: EventDatePoint): boolean {
  const d = new Date(point.startMs);
  // Date-only events are stored as UTC midnight; use getUTCDay to avoid
  // timezone shift moving a Friday into Saturday or vice-versa.
  const day = point.isDateOnly ? d.getUTCDay() : d.getDay();
  return day === 0 || day === 6;
}

export function isEventWeekend(event: EventSummary): boolean {
  const dates = collectEventDatePoints(event);
  if (dates.length === 0) return false;
  return dates.some((point) => isDatePointWeekend(point));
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
  const dates = collectEventDatePoints(event);
  if (dates.length === 0) return null;
  const earliest = dates.reduce((min, date) => (date.startMs < min ? date.startMs : min), dates[0].startMs);
  return new Date(earliest);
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

export {
  createEventPath,
  createEventSlug,
  createSlug,
  buildEventShareUrl,
  closeEventHash,
  findEventBySlug,
  getPosterIdFromSlug,
  getUrlHash,
  getUrlEventCitySlug,
  getUrlEventSlug,
  openEventHash,
  updateUrlHash,
} from './eventSlug';

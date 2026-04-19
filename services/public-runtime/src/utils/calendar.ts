import type { EventSummary, EventDetail } from '@localpulse/api-contracts';
import { createEventPath } from '@/utils/event';

/**
 * Configurable base URL for event links in calendar entries.
 * Change this when the domain changes — all calendar links will update.
 */
const EVENT_BASE_URL = 'https://localpulse.nl';

export type CalendarProvider = 'google' | 'apple' | 'outlook' | 'yahoo';

export interface CalendarEventData {
  title: string;
  startDate: Date;
  endDate: Date;
  isAllDay: boolean;
  location: string | null;
  description: string;
  url: string;
}

/** Format Date to YYYYMMDD for all-day events. */
function formatDateOnly(date: Date): string {
  const y = date.getUTCFullYear();
  const m = String(date.getUTCMonth() + 1).padStart(2, '0');
  const d = String(date.getUTCDate()).padStart(2, '0');
  return `${y}${m}${d}`;
}

/** Format Date to YYYYMMDDTHHmmssZ for timed events. */
function formatDateTimeUtc(date: Date): string {
  const y = date.getUTCFullYear();
  const mo = String(date.getUTCMonth() + 1).padStart(2, '0');
  const d = String(date.getUTCDate()).padStart(2, '0');
  const h = String(date.getUTCHours()).padStart(2, '0');
  const mi = String(date.getUTCMinutes()).padStart(2, '0');
  const s = String(date.getUTCSeconds()).padStart(2, '0');
  return `${y}${mo}${d}T${h}${mi}${s}Z`;
}

/** Format Date for Yahoo (YYYYMMDDTHHMMSS without the Z). */
function formatDateTimeYahoo(date: Date): string {
  return formatDateTimeUtc(date).replace('Z', '');
}

/** Calculate duration in HH:MM format for Yahoo. */
function formatDurationYahoo(startDate: Date, endDate: Date): string {
  const diffMs = endDate.getTime() - startDate.getTime();
  const hours = Math.floor(diffMs / (1000 * 60 * 60));
  const minutes = Math.floor((diffMs % (1000 * 60 * 60)) / (1000 * 60));
  return `${String(hours).padStart(2, '0')}${String(minutes).padStart(2, '0')}`;
}

const DATE_ONLY_PATTERN = /^\d{4}-\d{2}-\d{2}$/;
const HAS_EXPLICIT_TIMEZONE_PATTERN = /(?:Z|[+-]\d{2}:\d{2})$/i;
const DEFAULT_EVENT_DURATION_HOURS = 3;
const ICS_LINE_MAX_OCTETS = 75;
const UTF8_ENCODER = new TextEncoder();

export function normalizeCalendarDateTimeInput(rawDatetime: string): string {
  return HAS_EXPLICIT_TIMEZONE_PATTERN.test(rawDatetime) ? rawDatetime : `${rawDatetime}Z`;
}

function addressIncludesCity(address: string, city: string): boolean {
  const normalizedAddress = address.trim().toLowerCase();
  const normalizedCity = city.trim().toLowerCase();
  return !!normalizedCity && normalizedAddress.includes(normalizedCity);
}

/**
 * Parse a raw datetime string into a start Date and an all-day flag.
 * Date-only strings (YYYY-MM-DD) become UTC all-day dates; missing or
 * unparseable values fall back to "now".
 */
function parseCalendarStartDate(
  rawDatetime: string | null | undefined,
): { date: Date; isAllDay: boolean } {
  if (rawDatetime && DATE_ONLY_PATTERN.test(rawDatetime)) {
    const [y, m, d] = rawDatetime.split('-').map(Number);
    return { date: new Date(Date.UTC(y, m - 1, d)), isAllDay: true };
  }
  if (rawDatetime) {
    const parsed = new Date(normalizeCalendarDateTimeInput(rawDatetime));
    if (!Number.isNaN(parsed.getTime())) return { date: parsed, isAllDay: false };
  }
  return { date: new Date(), isAllDay: false };
}

const ONE_DAY_MS = 24 * 60 * 60 * 1000;

/**
 * Compute the calendar end date.  For all-day events the end is the day
 * after the last date (multi-day aware); for timed events it prefers the
 * authoritative `stop` ISO from the first event_datetime_ranges entry, and
 * falls back to the default duration only when no stop is known.
 */
function buildCalendarEndDate(
  startDate: Date,
  isAllDay: boolean,
  datetimes: string[] | null | undefined,
  stopIso?: string | null,
): Date {
  if (!isAllDay) {
    if (stopIso) {
      const parsed = new Date(stopIso);
      if (!Number.isNaN(parsed.getTime()) && parsed.getTime() > startDate.getTime()) {
        return parsed;
      }
    }
    return new Date(startDate.getTime() + DEFAULT_EVENT_DURATION_HOURS * 60 * 60 * 1000);
  }
  if (datetimes && datetimes.length > 1) {
    const sorted = [...datetimes]
      .map((dt) => new Date(dt))
      .filter((d) => !Number.isNaN(d.getTime()))
      .sort((a, b) => a.getTime() - b.getTime());
    if (sorted.length > 1) {
      return new Date(sorted[sorted.length - 1].getTime() + ONE_DAY_MS);
    }
  }
  return new Date(startDate.getTime() + ONE_DAY_MS);
}

/**
 * Assemble a display-friendly location string from venue name, city, and
 * Google Places address, deduplicating the city when it already appears in
 * the address.
 */
function buildCalendarLocation(
  event: EventSummary,
  detail?: EventDetail | null,
): string | null {
  const locationParts: string[] = [];
  const address: string | null = null;
  if (event.venue_name) locationParts.push(event.venue_name);
  if (event.venue_city && (!address || !addressIncludesCity(address, event.venue_city))) {
    locationParts.push(event.venue_city);
  }
  if (address) locationParts.push(address);
  return locationParts.length > 0 ? locationParts.join(', ') : null;
}

/**
 * Build CalendarEventData from an EventSummary (poster card) or EventDetail (event page).
 */
export function buildCalendarEventData(
  event: EventSummary,
  detail?: EventDetail | null,
): CalendarEventData {
  const eventPath = createEventPath(event);
  const url = `${EVENT_BASE_URL}${eventPath}`;

  const { date: startDate, isAllDay } = parseCalendarStartDate(event.event_datetime);
  const firstRangeStop = detail?.event.event_datetime_ranges?.[0]?.stop ?? null;
  const endDate = buildCalendarEndDate(
    startDate,
    isAllDay,
    event.event_datetimes,
    firstRangeStop,
  );
  const location = buildCalendarLocation(event, detail);

  // Build rich description
  const descParts: string[] = [];

  if (detail?.event.description) {
    descParts.push(detail.event.description);
  }

  const performers = detail?.event.performers ?? event.performers;
  if (performers && performers.length > 0) {
    descParts.push(`Featuring: ${performers.join(', ')}`);
  }

  if (event.venue_name) {
    const venueLine = event.venue_city
      ? `Venue: ${event.venue_name}, ${event.venue_city}`
      : `Venue: ${event.venue_name}`;
    descParts.push(venueLine);
  }

  descParts.push(`More info: ${url}`);

  return {
    title: event.title,
    startDate,
    endDate,
    isAllDay,
    location,
    description: descParts.join('\n\n'),
    url,
  };
}

/**
 * Generate a Google Calendar URL.
 */
export function buildGoogleCalendarUrl(data: CalendarEventData): string {
  const params = new URLSearchParams();
  params.set('action', 'TEMPLATE');
  params.set('text', data.title);

  if (data.isAllDay) {
    params.set('dates', `${formatDateOnly(data.startDate)}/${formatDateOnly(data.endDate)}`);
  } else {
    params.set('dates', `${formatDateTimeUtc(data.startDate)}/${formatDateTimeUtc(data.endDate)}`);
  }

  if (data.location) params.set('location', data.location);
  params.set('details', data.description);

  return `https://calendar.google.com/calendar/render?${params.toString()}`;
}

/**
 * Generate a Yahoo Calendar URL.
 */
export function buildYahooCalendarUrl(data: CalendarEventData): string {
  const params = new URLSearchParams();
  params.set('v', '60');
  params.set('title', data.title);

  if (data.isAllDay) {
    params.set('st', formatDateOnly(data.startDate));
    params.set('et', formatDateOnly(data.endDate));
    params.set('allday', '1');
  } else {
    params.set('st', formatDateTimeYahoo(data.startDate));
    params.set('dur', formatDurationYahoo(data.startDate, data.endDate));
  }

  if (data.location) params.set('in_loc', data.location);
  params.set('desc', data.description);

  return `https://calendar.yahoo.com/?${params.toString()}`;
}

/**
 * Generate an Outlook.com URL.
 */
export function buildOutlookUrl(data: CalendarEventData): string {
  const params = new URLSearchParams();
  params.set('rru', 'addevent');
  params.set('subject', data.title);
  params.set('startdt', data.startDate.toISOString());
  params.set('enddt', data.endDate.toISOString());
  if (data.isAllDay) params.set('allday', 'true');
  if (data.location) params.set('location', data.location);
  params.set('body', data.description);
  params.set('path', '/calendar/action/compose');

  return `https://outlook.live.com/calendar/0/action/compose?${params.toString()}`;
}

/** Fold ICS lines at 75 octets per RFC 5545. */
function foldLine(line: string): string {
  if (UTF8_ENCODER.encode(line).length <= ICS_LINE_MAX_OCTETS) return line;
  const parts: string[] = [];
  let current = '';
  for (const char of line) {
    const candidate = current ? `${current}${char}` : char;
    if (current && UTF8_ENCODER.encode(candidate).length > ICS_LINE_MAX_OCTETS) {
      parts.push(current);
      current = ` ${char}`;
      continue;
    }
    current = candidate;
  }
  if (current) {
    parts.push(current);
  }
  return parts.join('\r\n');
}

/** Escape text values for ICS format. */
function escapeIcsText(text: string): string {
  return text
    .replace(/\\/g, '\\\\')
    .replace(/;/g, '\\;')
    .replace(/,/g, '\\,')
    .replace(/\r\n?|\n/g, '\\n');
}

function buildIcsUid(url: string): string {
  const source = (() => {
    try {
      const pathname = new URL(url).pathname.replace(/^\/|\/$/g, '');
      return pathname || url;
    } catch {
      return url;
    }
  })();

  const normalized = source
    .replace(/[^a-zA-Z0-9._-]+/g, '-')
    .replace(/^-+|-+$/g, '');

  return `${normalized || 'event'}@localpulse.nl`;
}

/**
 * Generate an ICS file content string (for Apple Calendar / Outlook desktop).
 */
export function buildIcsContent(data: CalendarEventData): string {
  const lines: string[] = [
    'BEGIN:VCALENDAR',
    'VERSION:2.0',
    'PRODID:-//Local Pulse//Event Calendar//EN',
    'CALSCALE:GREGORIAN',
    'METHOD:PUBLISH',
    'BEGIN:VEVENT',
  ];

  if (data.isAllDay) {
    lines.push(foldLine(`DTSTART;VALUE=DATE:${formatDateOnly(data.startDate)}`));
    lines.push(foldLine(`DTEND;VALUE=DATE:${formatDateOnly(data.endDate)}`));
  } else {
    lines.push(foldLine(`DTSTART:${formatDateTimeUtc(data.startDate)}`));
    lines.push(foldLine(`DTEND:${formatDateTimeUtc(data.endDate)}`));
  }

  lines.push(foldLine(`SUMMARY:${escapeIcsText(data.title)}`));
  lines.push(foldLine(`DESCRIPTION:${escapeIcsText(data.description)}`));
  if (data.location) {
    lines.push(foldLine(`LOCATION:${escapeIcsText(data.location)}`));
  }
  lines.push(foldLine(`URL:${data.url}`));
  lines.push(`UID:${buildIcsUid(data.url)}`);
  lines.push(`DTSTAMP:${formatDateTimeUtc(new Date())}`);
  lines.push('END:VEVENT');
  lines.push('END:VCALENDAR');

  return lines.join('\r\n');
}

/**
 * Trigger download of an ICS file.
 */
export function downloadIcsFile(data: CalendarEventData, filename?: string): void {
  const content = buildIcsContent(data);
  const blob = new Blob([content], { type: 'text/calendar;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename ?? `${data.title.replace(/[^a-zA-Z0-9]/g, '-').slice(0, 40)}.ics`;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}

/**
 * Open calendar for a given provider.
 */
export function openCalendar(provider: CalendarProvider, data: CalendarEventData): void {
  switch (provider) {
    case 'google':
      window.open(buildGoogleCalendarUrl(data), '_blank', 'noopener,noreferrer');
      break;
    case 'apple':
      downloadIcsFile(data);
      break;
    case 'outlook':
      window.open(buildOutlookUrl(data), '_blank', 'noopener,noreferrer');
      break;
    case 'yahoo':
      window.open(buildYahooCalendarUrl(data), '_blank', 'noopener,noreferrer');
      break;
  }
}

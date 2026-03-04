import type { CalendarEventPayload } from './types';

const DATE_ONLY_PATTERN = /^\d{4}-\d{2}-\d{2}$/;
const DEFAULT_DURATION_MS = 2 * 60 * 60 * 1000;

/**
 * Datetime normalization strategy (deterministic):
 * - Date-only strings (YYYY-MM-DD): treated as all-day events.
 * - ISO datetime with offset (e.g. +02:00 / Z): offset is preserved through
 *   standard Date parsing, then converted to UTC for calendar payloads.
 * - Naive ISO datetime (no offset): treated as UTC.
 */
function parseToUtcMs(isoString: string): number {
  const parsed = new Date(isoString);
  return parsed.getTime();
}

export function buildCalendarPayload(opts: {
  title: string;
  datetime: string;
  location: string | null;
  description: string | null;
}): CalendarEventPayload {
  const { title, datetime, location, description } = opts;
  const isAllDay = DATE_ONLY_PATTERN.test(datetime);

  if (isAllDay) {
    const [year, month, day] = datetime.split('-').map(Number);
    const startMs = Date.UTC(year, month - 1, day);
    const endMs = startMs + 24 * 60 * 60 * 1000;
    return {
      title,
      start: new Date(startMs).toISOString(),
      end: new Date(endMs).toISOString(),
      location,
      description,
      isAllDay: true,
    };
  }

  const startMs = parseToUtcMs(datetime);
  const endMs = startMs + DEFAULT_DURATION_MS;
  return {
    title,
    start: new Date(startMs).toISOString(),
    end: new Date(endMs).toISOString(),
    location,
    description,
    isAllDay: false,
  };
}

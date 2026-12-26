import type { EventSummary } from '@localpulse/api-contracts';
import type { CatalogCity } from '@/lib/api/catalog';
import { getZonedDate, formatTime24h, VENUE_TIMEZONE } from '@/utils/date';
import { formatPricingPayload, type PricingPayload } from '@/utils/pricing';

const MONTHS_LONG = [
  'January',
  'February',
  'March',
  'April',
  'May',
  'June',
  'July',
  'August',
  'September',
  'October',
  'November',
  'December',
] as const;

const MONTHS_SHORT = [
  'Jan',
  'Feb',
  'Mar',
  'Apr',
  'May',
  'Jun',
  'Jul',
  'Aug',
  'Sep',
  'Oct',
  'Nov',
  'Dec',
] as const;

const WEEKDAYS_LONG = [
  'Monday',
  'Tuesday',
  'Wednesday',
  'Thursday',
  'Friday',
  'Saturday',
  'Sunday',
] as const;

const WEEKDAYS_SHORT = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'] as const;

export const CALENDAR_WEEKDAY_HEADERS = ['Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa', 'Su'] as const;

const DATE_ONLY_REGEX = /^(\d{4})-(\d{2})-(\d{2})$/;

export function pad2(n: number): string {
  return String(n).padStart(2, '0');
}

export function toDayKey(year: number, month: number, day: number): string {
  return `${year}-${pad2(month)}-${pad2(day)}`;
}

export function parseDayKey(dayKey: string): { year: number; month: number; day: number } | null {
  const match = DATE_ONLY_REGEX.exec(dayKey);
  if (!match) return null;
  return {
    year: Number(match[1]),
    month: Number(match[2]),
    day: Number(match[3]),
  };
}

export function getZonedDayKey(
  input: string | Date,
  timeZone: string = VENUE_TIMEZONE,
): string | null {
  if (typeof input === 'string' && DATE_ONLY_REGEX.test(input)) {
    return input;
  }
  const iso = input instanceof Date ? input.toISOString() : input;
  const parts = getZonedDate(iso, timeZone);
  if (!parts) return null;
  return toDayKey(parts.year, parts.month, parts.day);
}

export function addDaysToKey(dayKey: string, delta: number): string {
  const parts = parseDayKey(dayKey);
  if (!parts) return dayKey;
  const d = new Date(Date.UTC(parts.year, parts.month - 1, parts.day + delta));
  return toDayKey(d.getUTCFullYear(), d.getUTCMonth() + 1, d.getUTCDate());
}

/** Monday = 0, ..., Sunday = 6 */
export function getDayOfWeekMon0(dayKey: string): number {
  const parts = parseDayKey(dayKey);
  if (!parts) return 0;
  const utcDay = new Date(Date.UTC(parts.year, parts.month - 1, parts.day)).getUTCDay();
  return (utcDay + 6) % 7;
}

export function getWeekdayName(dayKey: string, short = false): string {
  const idx = getDayOfWeekMon0(dayKey);
  return short ? WEEKDAYS_SHORT[idx] : WEEKDAYS_LONG[idx];
}

export function getMonthName(month1Based: number, short = false): string {
  const idx = Math.max(0, Math.min(11, month1Based - 1));
  return short ? MONTHS_SHORT[idx] : MONTHS_LONG[idx];
}

/** "Sat 26 Dec" */
export function formatShortDayHeading(dayKey: string): string {
  const parts = parseDayKey(dayKey);
  if (!parts) return dayKey;
  return `${getWeekdayName(dayKey, true)} ${parts.day} ${getMonthName(parts.month, true)}`;
}

/** "Saturday 26 December" */
export function formatLongDayHeading(dayKey: string): string {
  const parts = parseDayKey(dayKey);
  if (!parts) return dayKey;
  return `${getWeekdayName(dayKey, false)} ${parts.day} ${getMonthName(parts.month, false)}`;
}

/** "28 December" or "28 Dec" */
export function formatDayMonth(dayKey: string, shortMonth = false): string {
  const parts = parseDayKey(dayKey);
  if (!parts) return dayKey;
  return `${parts.day} ${getMonthName(parts.month, shortMonth)}`;
}

/** "28 Dec to 3 Jan" / "28 December to 3 January" / "4 to 10 January" */
export function formatWeekRangeLabel(
  startKey: string,
  endKey: string,
  shortMonth = false,
): string {
  const start = parseDayKey(startKey);
  const end = parseDayKey(endKey);
  if (!start || !end) return `${startKey} to ${endKey}`;
  if (start.month === end.month && start.year === end.year) {
    return `${start.day} to ${end.day} ${getMonthName(end.month, shortMonth)}`;
  }
  return `${start.day} ${getMonthName(start.month, shortMonth)} to ${end.day} ${getMonthName(end.month, shortMonth)}`;
}

export function getWeekendDayKeys(todayKey: string): string[] {
  const dow = getDayOfWeekMon0(todayKey);
  if (dow === 5) {
    return [todayKey, addDaysToKey(todayKey, 1)];
  }
  if (dow === 6) {
    return [todayKey];
  }
  const daysToSat = 5 - dow;
  return [addDaysToKey(todayKey, daysToSat), addDaysToKey(todayKey, daysToSat + 1)];
}

export function getWeekRangeFromOffset(
  todayKey: string,
  weekOffset = 0,
): { startKey: string; endKey: string; dayKeys: string[] } {
  const dow = getDayOfWeekMon0(todayKey);
  const daysToNextMonday = 7 - dow;
  const startKey = addDaysToKey(todayKey, daysToNextMonday + weekOffset * 7);
  const dayKeys = Array.from({ length: 7 }, (_, i) => addDaysToKey(startKey, i));
  return {
    startKey,
    endKey: dayKeys[6]!,
    dayKeys,
  };
}

export function getEventOccurrenceDayKeys(
  event: EventSummary,
  timeZone: string = VENUE_TIMEZONE,
): string[] {
  const keys = new Set<string>();
  const addIso = (iso: string | null | undefined) => {
    if (!iso) return;
    const key = getZonedDayKey(iso, timeZone);
    if (key) keys.add(key);
  };
  addIso(event.event_datetime);
  if (event.event_datetimes) {
    for (const iso of event.event_datetimes) addIso(iso);
  }
  return [...keys].sort();
}

export function getEventPrimaryIsoForDay(
  event: EventSummary,
  dayKey: string,
  timeZone: string = VENUE_TIMEZONE,
): string | null {
  const candidates: string[] = [];
  if (event.event_datetime) candidates.push(event.event_datetime);
  if (event.event_datetimes) {
    for (const iso of event.event_datetimes) {
      if (iso && !candidates.includes(iso)) candidates.push(iso);
    }
  }
  for (const iso of candidates) {
    if (getZonedDayKey(iso, timeZone) === dayKey) return iso;
  }
  return event.event_datetime ?? event.event_datetimes?.[0] ?? null;
}

export function getEventStartMinutes(
  iso: string | null | undefined,
  timeZone: string = VENUE_TIMEZONE,
): number | null {
  if (!iso || DATE_ONLY_REGEX.test(iso)) return null;
  const parts = getZonedDate(iso, timeZone);
  if (!parts) return null;
  return parts.hour * 60 + parts.minute;
}

export function formatEventTimeOrEmpty(iso: string | null | undefined): string {
  if (!iso || DATE_ONLY_REGEX.test(iso)) return '';
  return formatTime24h(iso);
}

export function sortEventsForDay(
  events: EventSummary[],
  dayKey: string,
): EventSummary[] {
  return [...events].sort((a, b) => {
    const minA = getEventStartMinutes(getEventPrimaryIsoForDay(a, dayKey));
    const minB = getEventStartMinutes(getEventPrimaryIsoForDay(b, dayKey));
    if (minA !== null && minB !== null && minA !== minB) return minA - minB;
    if (minA !== null && minB === null) return -1;
    if (minA === null && minB !== null) return 1;
    return a.title.localeCompare(b.title);
  });
}

export function indexEventsByDay(events: EventSummary[]): Map<string, EventSummary[]> {
  const map = new Map<string, EventSummary[]>();
  for (const event of events) {
    const keys = getEventOccurrenceDayKeys(event);
    for (const key of keys) {
      const list = map.get(key);
      if (list) {
        list.push(event);
      } else {
        map.set(key, [event]);
      }
    }
  }
  for (const [dayKey, list] of map) {
    map.set(dayKey, sortEventsForDay(list, dayKey));
  }
  return map;
}

export interface TodayBuckets {
  before18: EventSummary[];
  evening: EventSummary[];
  late: EventSummary[];
}

export function bucketTodayEvents(
  events: EventSummary[],
  todayKey: string,
): TodayBuckets {
  const sorted = sortEventsForDay(events, todayKey);
  const before18: EventSummary[] = [];
  const evening: EventSummary[] = [];
  const late: EventSummary[] = [];

  for (const event of sorted) {
    const iso = getEventPrimaryIsoForDay(event, todayKey);
    const minutes = getEventStartMinutes(iso);
    if (minutes === null || minutes < 18 * 60) {
      before18.push(event);
    } else if (minutes < 21 * 60) {
      evening.push(event);
    } else {
      late.push(event);
    }
  }

  return { before18, evening, late };
}

const FAMILY_FRIENDLY_TAGS = new Set([
  'family-friendly',
  'family friendly',
  'family',
  'family theater',
  'family show',
  'family musical',
  'family humor',
  'kids',
  'kids theater',
  'kids film',
  'kids music',
  'children',
  "children's theater",
  'all-ages',
  'all ages',
  'gezin',
  'jeugd',
  'peuter',
  'kleuter',
]);

export function isEventFamilyFriendly(event: EventSummary): boolean {
  const tags = event.tags;
  if (!Array.isArray(tags) || tags.length === 0) return false;
  return tags.some((tag) => {
    const normalized = tag.trim().toLowerCase();
    return FAMILY_FRIENDLY_TAGS.has(normalized);
  });
}

export function isEventFree(event: EventSummary): boolean {
  const pricing = event.pricing as PricingPayload | null | undefined;
  if (!pricing || typeof pricing !== 'object') return false;
  if (pricing.free === true) return true;
  if (typeof pricing.amount === 'number' && pricing.amount === 0) return true;
  if (typeof pricing.min === 'number' && pricing.min === 0 && (pricing.max === undefined || pricing.max === 0)) {
    return true;
  }
  return false;
}

export function formatEventRowPrice(
  raw: EventSummary['pricing'],
): { text: string; muted: boolean } {
  const pricing = raw as PricingPayload | null | undefined;
  if (!pricing || typeof pricing !== 'object') {
    return { text: '', muted: true };
  }
  if (pricing.free === true) {
    return { text: 'Free', muted: false };
  }
  const formatted = formatPricingPayload(pricing);
  if (!formatted) {
    return { text: '', muted: true };
  }
  if (formatted === 'FREE') {
    return { text: 'Free', muted: false };
  }
  return { text: formatted.replace(' - ', ' to '), muted: false };
}

export interface CalendarDayCell {
  dayKey: string | null;
  dayNumber: number | null;
  count: number;
  isPast: boolean;
  isToday: boolean;
}

export interface CalendarMonthModel {
  year: number;
  month: number;
  label: string;
  weeks: CalendarDayCell[][];
}

export function buildCalendarMonthGrid(
  year: number,
  month: number,
  todayKey: string,
  countsByDay: Map<string, number>,
  options?: { includeYear?: boolean; trimWeeksBeforeToday?: boolean },
): CalendarMonthModel {
  const firstKey = toDayKey(year, month, 1);
  const daysInMonth = new Date(Date.UTC(year, month, 0)).getUTCDate();
  const leadingBlanks = getDayOfWeekMon0(firstKey);

  const cells: CalendarDayCell[] = [];
  for (let i = 0; i < leadingBlanks; i += 1) {
    cells.push({ dayKey: null, dayNumber: null, count: 0, isPast: false, isToday: false });
  }
  for (let day = 1; day <= daysInMonth; day += 1) {
    const dayKey = toDayKey(year, month, day);
    cells.push({
      dayKey,
      dayNumber: day,
      count: countsByDay.get(dayKey) ?? 0,
      isPast: dayKey < todayKey,
      isToday: dayKey === todayKey,
    });
  }
  while (cells.length % 7 !== 0) {
    cells.push({ dayKey: null, dayNumber: null, count: 0, isPast: false, isToday: false });
  }

  let weeks: CalendarDayCell[][] = [];
  for (let i = 0; i < cells.length; i += 7) {
    weeks.push(cells.slice(i, i + 7));
  }

  if (options?.trimWeeksBeforeToday) {
    const todayWeekIndex = weeks.findIndex((week) =>
      week.some((cell) => cell.dayKey === todayKey),
    );
    if (todayWeekIndex > 0) {
      weeks = weeks.slice(todayWeekIndex);
    }
  }

  const label = options?.includeYear
    ? `${getMonthName(month, false)} ${year}`
    : getMonthName(month, false);

  return { year, month, label, weeks };
}

export interface LaterMonthItem {
  monthKey: string;
  label: string;
  count: number;
  isOverflow?: boolean;
}

export function buildLaterMonthCounts(
  todayKey: string,
  countsByDay: Map<string, number>,
): LaterMonthItem[] {
  const todayParts = parseDayKey(todayKey);
  if (!todayParts) return [];

  const firstLaterIndex = todayParts.year * 12 + (todayParts.month - 1) + 2;
  const items: LaterMonthItem[] = [];

  for (let offset = 0; offset < 5; offset += 1) {
    const idx = firstLaterIndex + offset;
    const y = Math.floor(idx / 12);
    const m = (idx % 12) + 1;
    const prefix = `${y}-${pad2(m)}`;
    let count = 0;
    for (const [dayKey, dayCount] of countsByDay) {
      if (dayKey.startsWith(prefix)) count += dayCount;
    }
    items.push({
      monthKey: prefix,
      label: getMonthName(m, false),
      count,
    });
  }

  const overflowIdx = firstLaterIndex + 5;
  const overflowY = Math.floor(overflowIdx / 12);
  const overflowM = (overflowIdx % 12) + 1;
  const overflowPrefix = `${overflowY}-${pad2(overflowM)}`;
  let overflowCount = 0;
  for (const [dayKey, dayCount] of countsByDay) {
    if (dayKey.slice(0, 7) >= overflowPrefix) overflowCount += dayCount;
  }
  items.push({
    monthKey: `${overflowPrefix}+`,
    label: `${getMonthName(overflowM, false)} on`,
    count: overflowCount,
    isOverflow: true,
  });

  return items;
}

export interface CountryGroup {
  country: string;
  cities: CatalogCity[];
  cityCount: number;
  upcomingCount: number;
  todayCount: number;
  previewText: string;
}

export function formatCountryPreview(cities: CatalogCity[]): string {
  const byActivity = [...cities].sort(
    (a, b) => b.upcoming_count - a.upcoming_count || a.city.localeCompare(b.city),
  );
  if (byActivity.length === 0) return '';
  if (byActivity.length === 1) return byActivity[0]!.city;
  if (byActivity.length === 2) return `${byActivity[0]!.city} and ${byActivity[1]!.city}`;
  const remaining = byActivity.length - 2;
  return `${byActivity[0]!.city}, ${byActivity[1]!.city} and ${remaining} more`;
}

export function groupCitiesByCountry(cities: CatalogCity[]): CountryGroup[] {
  const map = new Map<string, CatalogCity[]>();
  for (const city of cities) {
    const country = city.country?.trim() || 'Other';
    const list = map.get(country);
    if (list) {
      list.push(city);
    } else {
      map.set(country, [city]);
    }
  }

  return [...map.entries()]
    .map(([country, list]) => {
      const sorted = [...list].sort((a, b) => a.city.localeCompare(b.city));
      const upcomingCount = sorted.reduce((sum, c) => sum + c.upcoming_count, 0);
      const todayCount = sorted.reduce((sum, c) => sum + c.today_count, 0);
      return {
        country,
        cities: sorted,
        cityCount: sorted.length,
        upcomingCount,
        todayCount,
        previewText: formatCountryPreview(sorted),
      };
    })
    .sort((a, b) => a.country.localeCompare(b.country));
}

export function formatNumber(value: number): string {
  return value.toLocaleString('en-US');
}

/** "1 venue" / "1,286 events". Pass `plural` for nouns that don't just take an s. */
export function formatCount(value: number, singular: string, plural = `${singular}s`): string {
  return `${formatNumber(value)} ${value === 1 ? singular : plural}`;
}

/** "Paradiso, Amsterdam", without repeating a city the venue name already ends with. */
export function formatVenueLine(
  venueName: string | null | undefined,
  city: string | null | undefined,
): string {
  const venue = venueName?.trim() ?? '';
  const place = city?.trim() ?? '';
  if (!venue || !place) return venue || place;
  const lowerVenue = venue.toLowerCase();
  const lowerPlace = place.toLowerCase();
  if (lowerVenue === lowerPlace || lowerVenue.endsWith(` ${lowerPlace}`)) return venue;
  return `${venue}, ${place}`;
}

/** "den-haag" becomes "Den Haag", for when the feed can't supply the real name. */
export function formatSlugAsName(slug: string): string {
  return slug
    .split('-')
    .filter(Boolean)
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(' ');
}

export function chunkIntoRows<T>(items: readonly T[], perRow: number): T[][] {
  const rows: T[][] = [];
  for (let i = 0; i < items.length; i += perRow) {
    rows.push(items.slice(i, i + perRow));
  }
  return rows;
}

// Extreme banners or strips would starve the rest of their row, so they crop.
const MIN_POSTER_RATIO = 0.7;
const MAX_POSTER_RATIO = 2;

export function clampPosterRatio(width: number, height: number): number | null {
  if (!(width > 0) || !(height > 0)) return null;
  return Math.min(MAX_POSTER_RATIO, Math.max(MIN_POSTER_RATIO, width / height));
}

export function formatCountryWithArticle(country: string): string {
  const normalized = country.trim();
  if (/^netherlands$/i.test(normalized)) return 'the Netherlands';
  if (/^united kingdom$/i.test(normalized)) return 'the United Kingdom';
  if (/^united states$/i.test(normalized)) return 'the United States';
  return normalized;
}

export function formatEventKindLabel(eventType: string | null | undefined): string {
  if (!eventType) return '';
  return eventType.replace(/_/g, ' ').trim();
}

export function formatEventKindSentenceCase(eventType: string | null | undefined): string {
  const cleaned = formatEventKindLabel(eventType);
  if (!cleaned) return '';
  if (cleaned === cleaned.toUpperCase() && cleaned.length > 2) {
    return cleaned.charAt(0) + cleaned.slice(1).toLowerCase();
  }
  return cleaned.charAt(0).toUpperCase() + cleaned.slice(1);
}

/** "Sat 26 Dec" or "Sat 2 Jan 2027" when year differs from current Amsterdam year. */
export function formatShortEventDate(
  iso: string | null | undefined,
  now: Date = new Date(),
): string {
  if (!iso) return '';
  const dayKey = getZonedDayKey(iso, VENUE_TIMEZONE);
  if (!dayKey) return '';
  const parts = parseDayKey(dayKey);
  const todayKey = getZonedDayKey(now, VENUE_TIMEZONE);
  const currentYear = todayKey ? parseDayKey(todayKey)?.year : null;
  if (!parts) return '';
  const base = formatShortDayHeading(dayKey);
  if (currentYear && parts.year !== currentYear) {
    return `${base} ${parts.year}`;
  }
  return base;
}

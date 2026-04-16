export interface FormattedDate {
  month: string;
  day: number;
}

/**
 * Badge display data — always a single primary date plus a count of extra
 * occurrences. The badge never morphs into a range; multi-occurrence events
 * are indicated by the "+N" pip and elaborated in the schedule module.
 */
export interface DateBadgeData {
  isTba: boolean;
  date: FormattedDate | null;
  extraCount: number;
}

function parseIsoDateParts(isoString: string): { year: number; month: number; day: number } | null {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(isoString);
  if (!match) return null;
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  if (!Number.isFinite(year) || !Number.isFinite(month) || !Number.isFinite(day)) return null;
  if (month < 1 || month > 12) return null;
  if (day < 1 || day > 31) return null;
  return { year, month, day };
}

function toUtcDateForDisplay(isoString: string): Date {
  const parts = parseIsoDateParts(isoString);
  if (parts) {
    return new Date(Date.UTC(parts.year, parts.month - 1, parts.day));
  }

  const parsed = new Date(isoString);
  if (!Number.isNaN(parsed.getTime())) return parsed;

  const fallbackParts = /^(\d{4})-(\d{2})-(\d{2})/.exec(isoString);
  if (fallbackParts) {
    return new Date(
      Date.UTC(Number(fallbackParts[1]), Number(fallbackParts[2]) - 1, Number(fallbackParts[3]))
    );
  }

  return parsed;
}

export function formatSingleDate(isoString: string): FormattedDate {
  const date = toUtcDateForDisplay(isoString);
  const month = date
    .toLocaleDateString('en-US', { month: 'short', timeZone: 'UTC' })
    .toUpperCase();
  const day = date.getUTCDate();
  return { month, day };
}

function sortDateStrings(values: string[]): string[] {
  const parsed = values
    .map((value) => ({ value, parsed: new Date(value) }))
    .filter((item) => !Number.isNaN(item.parsed.getTime()))
    .sort((a, b) => a.parsed.getTime() - b.parsed.getTime());

  return parsed.map((item) => item.value);
}

/**
 * Build the badge render data from the primary datetime plus optional
 * additional starts. Always returns a single primary date; `extraCount` is
 * used to render the "+N" pip for multi-occurrence events.
 *
 * The primary date is either the provided `datetime` or the earliest entry in
 * `datetimes` when `datetime` is absent. `extraCount` is `datetimes.length - 1`
 * whenever `datetimes` has more than one entry.
 */
export function getDateBadgeData(
  datetime: string | null,
  datetimes: string[] | null
): DateBadgeData {
  const datetimesLength = datetimes?.length ?? 0;
  // Sort only when it actually matters — datetimes with 2+ entries AND no
  // explicit primary datetime to anchor on. Avoids the O(n log n) parse+sort
  // on the common single-date path.
  const primaryIso =
    datetime
    ?? (datetimesLength > 1 ? sortDateStrings(datetimes!)[0] : datetimes?.[0])
    ?? null;

  if (!primaryIso) {
    return { isTba: true, date: null, extraCount: 0 };
  }

  return {
    isTba: false,
    date: formatSingleDate(primaryIso),
    extraCount: Math.max(0, datetimesLength - 1),
  };
}

export function formatFullDate(isoString: string): string {
  const date = toUtcDateForDisplay(isoString);
  return date.toLocaleDateString('en-US', {
    weekday: 'long',
    year: 'numeric',
    month: 'long',
    day: 'numeric',
    timeZone: 'UTC',
  });
}

export function formatCompactDate(isoString: string): string {
  const date = toUtcDateForDisplay(isoString);
  return date.toLocaleDateString('en-US', {
    weekday: 'short',
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    timeZone: 'UTC',
  });
}

/**
 * Current venue timezone. Every live Local Pulse venue is in Amsterdam; a
 * per-venue timezone field is a future improvement. Time formatters use this
 * as their default so wall-clock output matches what authors/agents wrote
 * in `event_datetime_ranges` (ISO strings with `+01:00` / `+02:00` offsets).
 */
export const VENUE_TIMEZONE = 'Europe/Amsterdam';

const ZONED_PART_FORMATTERS = new Map<string, Intl.DateTimeFormat>();

function zonedPartFormatter(timeZone: string): Intl.DateTimeFormat {
  const cached = ZONED_PART_FORMATTERS.get(timeZone);
  if (cached) return cached;
  const fmt = new Intl.DateTimeFormat('en-US', {
    timeZone,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  });
  ZONED_PART_FORMATTERS.set(timeZone, fmt);
  return fmt;
}

type ZonedDate = { year: number; month: number; day: number; hour: number; minute: number };

function decodeZonedDate(date: Date, timeZone: string): ZonedDate {
  const parts = Object.fromEntries(
    zonedPartFormatter(timeZone).formatToParts(date).map((p) => [p.type, p.value]),
  );
  return {
    year: Number(parts.year),
    month: Number(parts.month),
    day: Number(parts.day),
    hour: parts.hour === '24' ? 0 : Number(parts.hour),
    minute: Number(parts.minute),
  };
}

function getZonedDate(
  isoString: string,
  timeZone: string = VENUE_TIMEZONE,
): ZonedDate | null {
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return null;
  return decodeZonedDate(date, timeZone);
}

export function formatTime(isoString: string): string {
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return '';
  return date.toLocaleTimeString('en-US', {
    hour: 'numeric',
    minute: '2-digit',
    timeZone: VENUE_TIMEZONE,
  });
}

export function formatTime2Digit(isoString: string): string {
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return '';
  return date.toLocaleTimeString('en-US', {
    hour: '2-digit',
    minute: '2-digit',
    timeZone: VENUE_TIMEZONE,
  });
}

export function formatShortDate(dateStr: string | null): string {
  if (!dateStr) return '';
  const date = toUtcDateForDisplay(dateStr);
  return date.toLocaleDateString('en-US', { month: 'short', day: 'numeric', timeZone: 'UTC' });
}

const MS_PER_DAY = 86_400_000;

/**
 * "Which UTC calendar day is this instant on?" Two datetimes on the same UTC
 * day yield the same index. Shared by consecutive-day detection in dateShape
 * and the crosses-midnight / relative-date checks below.
 */
export function utcDayIndex(iso: string): number {
  const ts = new Date(iso).getTime();
  if (Number.isNaN(ts)) return Number.NaN;
  return Math.floor(ts / MS_PER_DAY);
}

/**
 * "23:00" — 24-hour HH:MM in the venue's local timezone. Used by the
 * schedule module where times need a mono-friendly compact rendering.
 * Default timezone: Europe/Amsterdam (see VENUE_TIMEZONE).
 */
export function formatTime24h(isoString: string): string {
  const parts = getZonedDate(isoString);
  if (!parts) return '';
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${pad(parts.hour)}:${pad(parts.minute)}`;
}

/**
 * Day index (days since the epoch) for an instant's calendar day in the
 * given timezone. Two instants on the same Amsterdam day share an index,
 * even if they straddle midnight UTC.
 */
export function zonedDayIndex(iso: string, timeZone: string = VENUE_TIMEZONE): number {
  const parts = getZonedDate(iso, timeZone);
  if (!parts) return Number.NaN;
  return Math.floor(Date.UTC(parts.year, parts.month - 1, parts.day) / MS_PER_DAY);
}

export interface FormattedTimeRange {
  startTime: string;
  endTime: string;
  /** true when the stop falls on a later UTC calendar day than the start. */
  crossesMidnight: boolean;
}

export function formatTimeRange24h(start: string, stop: string): FormattedTimeRange {
  const startParts = getZonedDate(start);
  const stopParts = getZonedDate(stop);
  const pad = (n: number) => String(n).padStart(2, '0');
  const hhmm = (p: ZonedDate | null) => (p ? `${pad(p.hour)}:${pad(p.minute)}` : '');
  const dayIndex = (p: ZonedDate | null) =>
    p ? Math.floor(Date.UTC(p.year, p.month - 1, p.day) / MS_PER_DAY) : Number.NaN;
  const startDay = dayIndex(startParts);
  const stopDay = dayIndex(stopParts);
  return {
    startTime: hhmm(startParts),
    endTime: hhmm(stopParts),
    crossesMidnight: Number.isFinite(startDay) && Number.isFinite(stopDay) && stopDay > startDay,
  };
}

export function formatRelativeDate(iso: string, now: Date = new Date()): string {
  const startDay = utcDayIndex(iso);
  if (!Number.isFinite(startDay)) return '';
  const nowDay = Math.floor(now.getTime() / MS_PER_DAY);
  const diff = startDay - nowDay;
  if (diff < 0) return 'Past';
  if (diff === 0) return 'Today';
  if (diff === 1) return 'Tomorrow';
  if (diff < 14) return `In ${diff} days`;
  const weeks = Math.round(diff / 7);
  if (weeks < 8) return `In ${weeks} weeks`;
  const months = Math.round(diff / 30);
  return `In ${months} months`;
}

/**
 * "Sat Dec 5" — 3-letter weekday + 3-letter month + unpadded day, in UTC. No
 * year, no comma. Used in the schedule summary line for single-date shapes.
 */
export function formatWeekdayMonthDay(iso: string): string {
  const date = toUtcDateForDisplay(iso);
  if (Number.isNaN(date.getTime())) return '';
  const weekday = date.toLocaleDateString('en-US', { weekday: 'short', timeZone: 'UTC' });
  const month = date.toLocaleDateString('en-US', { month: 'long', timeZone: 'UTC' });
  return `${weekday} ${month} ${date.getUTCDate()}`;
}

/**
 * "Wed 9" — 3-letter weekday + unpadded day of month, in UTC. No year, no
 * month; the caller supplies those elsewhere (typically the schedule's
 * summary line). Pass `includeMonth: true` for clusters that span months.
 */
export function formatShortDayLabel(
  iso: string,
  opts?: { includeMonth?: boolean },
): string {
  const date = toUtcDateForDisplay(iso);
  if (Number.isNaN(date.getTime())) return '';
  const weekday = date.toLocaleDateString('en-US', { weekday: 'short', timeZone: 'UTC' });
  const day = date.getUTCDate();
  if (opts?.includeMonth) {
    const month = date.toLocaleDateString('en-US', { month: 'long', timeZone: 'UTC' });
    return `${weekday} ${day} ${month}`;
  }
  return `${weekday} ${day}`;
}

/**
 * Weekday + date range label for a uniform multi-day run, e.g. "Thu 10 – Sat 12".
 * Dates are always included so the label stays unambiguous when it sits
 * between anomaly rows that already show their day number.
 */
export function formatDayRangeLabel(firstIso: string, lastIso: string): string {
  const first = toUtcDateForDisplay(firstIso);
  const last = toUtcDateForDisplay(lastIso);
  if (Number.isNaN(first.getTime()) || Number.isNaN(last.getTime())) return '';
  const firstWday = first.toLocaleDateString('en-US', { weekday: 'short', timeZone: 'UTC' });
  const lastWday = last.toLocaleDateString('en-US', { weekday: 'short', timeZone: 'UTC' });
  return `${firstWday} ${first.getUTCDate()} – ${lastWday} ${last.getUTCDate()}`;
}

/**
 * "Dec 9 – 13" when single-month, "Nov 29 – Dec 3" when the range crosses a
 * month boundary. Used by the summary line for multi-date shapes.
 */
export function formatMonthDayRange(firstIso: string, lastIso: string): string {
  const first = toUtcDateForDisplay(firstIso);
  const last = toUtcDateForDisplay(lastIso);
  if (Number.isNaN(first.getTime()) || Number.isNaN(last.getTime())) return '';
  const firstMonth = first.toLocaleDateString('en-US', { month: 'long', timeZone: 'UTC' });
  const lastMonth = last.toLocaleDateString('en-US', { month: 'long', timeZone: 'UTC' });
  if (firstMonth === lastMonth) {
    return `${firstMonth} ${first.getUTCDate()} – ${last.getUTCDate()}`;
  }
  return `${firstMonth} ${first.getUTCDate()} – ${lastMonth} ${last.getUTCDate()}`;
}

/**
 * "+3 days" / "+2 weeks" / "+N months" — positive offset from `referenceIso`
 * to `iso`. Used on cluster rows to express "how far in the future this
 * occurrence is relative to the next-up one". Returns empty string for
 * negative or zero offsets (caller should choose a different label for those).
 */
export function formatRelativeOffset(iso: string, referenceIso: string): string {
  const target = utcDayIndex(iso);
  const reference = utcDayIndex(referenceIso);
  if (!Number.isFinite(target) || !Number.isFinite(reference)) return '';
  const diff = target - reference;
  if (diff <= 0) return '';
  if (diff < 14) return `+${diff} days`;
  if (diff < 60) return `+${Math.round(diff / 7)} weeks`;
  return `+${Math.round(diff / 30)} months`;
}

/**
 * Convert an ISO datetime string to the YYYY-MM-DDTHH:mm format expected by
 * <input type="datetime-local">, expressed in the venue's local timezone
 * (Europe/Amsterdam by default). Round-trips with `fromDatetimeLocalValue`
 * so authors edit wall-clock times and never see UTC drift.
 */
export function toDatetimeLocalValue(iso: string | null | undefined): string {
  if (!iso) return '';
  const parts = getZonedDate(iso);
  if (!parts) return '';
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${parts.year}-${pad(parts.month)}-${pad(parts.day)}T${pad(parts.hour)}:${pad(parts.minute)}`;
}

/**
 * Interpret a datetime-local value as Europe/Amsterdam wall-clock and return
 * the equivalent UTC instant as an ISO-8601 `Z`-suffixed string. DST-aware:
 * computes the real offset at the given wall-clock instant via
 * `Intl.DateTimeFormat`, so CET and CEST both round-trip correctly.
 */
export function fromDatetimeLocalValue(value: string | null | undefined): string | null {
  if (!value) return null;
  const match = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::\d{2}(?:\.\d+)?)?$/.exec(value);
  if (!match) return null;

  const [, y, m, d, h, min] = match;
  // Treat the input first as UTC, then measure how far that instant's
  // wall-clock is from the intended wall-clock in the venue timezone, and
  // subtract that offset to get the real UTC instant.
  const asUtc = Date.UTC(Number(y), Number(m) - 1, Number(d), Number(h), Number(min));
  const parts = decodeZonedDate(new Date(asUtc), VENUE_TIMEZONE);
  const zonedUtcMs = Date.UTC(parts.year, parts.month - 1, parts.day, parts.hour, parts.minute);
  return new Date(asUtc - (zonedUtcMs - asUtc)).toISOString();
}

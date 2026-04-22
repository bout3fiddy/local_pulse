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

  const uniqueDays = new Set<number>();
  const pushDay = (iso: string | null | undefined) => {
    if (typeof iso !== 'string' || iso.length === 0) return;
    const day = zonedDayIndex(iso);
    if (Number.isFinite(day)) uniqueDays.add(day);
  };
  pushDay(primaryIso);
  if (datetimes) {
    for (const iso of datetimes) pushDay(iso);
  }

  return {
    isTba: false,
    date: formatSingleDate(primaryIso),
    extraCount: Math.max(0, uniqueDays.size - 1),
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

export function getZonedDate(
  isoString: string,
  timeZone: string = VENUE_TIMEZONE,
): ZonedDate | null {
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return null;
  return decodeZonedDate(date, timeZone);
}

/**
 * Compute the IANA-timezone offset (in minutes, positive for zones east of
 * UTC) for `date` in the given timezone. Used to project a UTC instant to
 * a venue-local wall-clock plus explicit offset — e.g. for Yahoo calendar
 * URLs that need `YYYYMMDDTHHmmss±HHMM`.
 *
 * Implementation reuses the module-scope `ZONED_PART_FORMATTERS` cache via
 * `decodeZonedDate`, so no new `Intl.DateTimeFormat` allocation occurs.
 */
export function getZonedOffsetMinutes(
  date: Date,
  timeZone: string = VENUE_TIMEZONE,
): number {
  const parts = decodeZonedDate(date, timeZone);
  const zonedAsUtcMs = Date.UTC(
    parts.year,
    parts.month - 1,
    parts.day,
    parts.hour,
    parts.minute,
  );
  // `zonedAsUtcMs` is minute-aligned (no seconds passed to Date.UTC).
  // `date.getTime()` may carry seconds/ms; subtracting without aligning
  // both sides leaks fractional minutes into `Math.round`, which shows
  // up as `+0159` instead of `+0200` for any datetime with non-zero
  // seconds. Floor the input to the minute so the difference is an
  // exact integer number of minutes.
  const dateMinuteMs = Math.floor(date.getTime() / 60_000) * 60_000;
  return (zonedAsUtcMs - dateMinuteMs) / 60_000;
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
 *
 * All schedule/day-label helpers in this module share this basis so that
 * "23:00" on day X always pairs with the day-X weekday/date label — no
 * off-by-one for late-night or overnight events (see the `formatTime24h`
 * alignment issue flagged in review).
 */
export function zonedDayIndex(iso: string, timeZone: string = VENUE_TIMEZONE): number {
  const parts = getZonedDate(iso, timeZone);
  if (!parts) return Number.NaN;
  return Math.floor(Date.UTC(parts.year, parts.month - 1, parts.day) / MS_PER_DAY);
}

const ZONED_LABEL_FORMATTERS = new Map<string, Intl.DateTimeFormat>();

function zonedLabelFormatter(
  timeZone: string,
  options: Intl.DateTimeFormatOptions,
): Intl.DateTimeFormat {
  const key = `${timeZone}:${JSON.stringify(options)}`;
  const cached = ZONED_LABEL_FORMATTERS.get(key);
  if (cached) return cached;
  const fmt = new Intl.DateTimeFormat('en-US', { ...options, timeZone });
  ZONED_LABEL_FORMATTERS.set(key, fmt);
  return fmt;
}

function zonedPartLabel(
  iso: string,
  options: Intl.DateTimeFormatOptions,
  timeZone: string = VENUE_TIMEZONE,
): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '';
  return zonedLabelFormatter(timeZone, options).format(date);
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
  const startDay = zonedDayIndex(iso);
  if (!Number.isFinite(startDay)) return '';
  const nowDay = zonedDayIndex(now.toISOString());
  if (!Number.isFinite(nowDay)) return '';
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
 * "Sat December 5" — 3-letter weekday + full month + unpadded day in the
 * venue timezone. No year, no comma. Used in the schedule summary line for
 * single-date shapes; the day/weekday match `formatTime24h` so late-night
 * events never show a previous-day label with next-day local time.
 */
export function formatWeekdayMonthDay(iso: string): string {
  const parts = getZonedDate(iso);
  if (!parts) return '';
  const weekday = zonedPartLabel(iso, { weekday: 'short' });
  const month = zonedPartLabel(iso, { month: 'long' });
  return `${weekday} ${month} ${parts.day}`;
}

/**
 * "Wed 9" — 3-letter weekday + unpadded day of month in the venue timezone.
 * No year, no month; the caller supplies those elsewhere (typically the
 * schedule's summary line). Pass `includeMonth: true` for clusters that
 * span months.
 */
export function formatShortDayLabel(
  iso: string,
  opts?: { includeMonth?: boolean },
): string {
  const parts = getZonedDate(iso);
  if (!parts) return '';
  const weekday = zonedPartLabel(iso, { weekday: 'short' });
  if (opts?.includeMonth) {
    const month = zonedPartLabel(iso, { month: 'long' });
    return `${weekday} ${parts.day} ${month}`;
  }
  return `${weekday} ${parts.day}`;
}

/**
 * Weekday + date range label for a uniform multi-day run, e.g. "Thu 10 – Sat 12".
 * Dates are always included so the label stays unambiguous when it sits
 * between anomaly rows that already show their day number. Both ends are
 * computed in the venue timezone.
 */
export function formatDayRangeLabel(firstIso: string, lastIso: string): string {
  const firstParts = getZonedDate(firstIso);
  const lastParts = getZonedDate(lastIso);
  if (!firstParts || !lastParts) return '';
  const firstWday = zonedPartLabel(firstIso, { weekday: 'short' });
  const lastWday = zonedPartLabel(lastIso, { weekday: 'short' });
  return `${firstWday} ${firstParts.day} – ${lastWday} ${lastParts.day}`;
}

/**
 * "Dec 9 – 13" when single-month, "Nov 29 – Dec 3" when the range crosses a
 * month boundary. Used by the summary line for multi-date shapes. Both ends
 * are computed in the venue timezone.
 */
export function formatMonthDayRange(firstIso: string, lastIso: string): string {
  const firstParts = getZonedDate(firstIso);
  const lastParts = getZonedDate(lastIso);
  if (!firstParts || !lastParts) return '';
  const firstMonth = zonedPartLabel(firstIso, { month: 'long' });
  const lastMonth = zonedPartLabel(lastIso, { month: 'long' });
  if (firstMonth === lastMonth) {
    return `${firstMonth} ${firstParts.day} – ${lastParts.day}`;
  }
  return `${firstMonth} ${firstParts.day} – ${lastMonth} ${lastParts.day}`;
}

/**
 * "+3 days" / "+2 weeks" / "+N months" — positive offset from `referenceIso`
 * to `iso`. Used on cluster rows to express "how far in the future this
 * occurrence is relative to the next-up one". Returns empty string for
 * negative or zero offsets (caller should choose a different label for those).
 * Calendar-day basis is the venue timezone so the offset matches what the
 * row's day label shows.
 */
export function formatRelativeOffset(iso: string, referenceIso: string): string {
  const target = zonedDayIndex(iso);
  const reference = zonedDayIndex(referenceIso);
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
 * an offset-bearing ISO-8601 string at the venue's local offset (e.g.
 * `2026-04-15T20:30:00+02:00` in summer, `+01:00` in winter). DST-aware:
 * computes the real offset at the given wall-clock instant via
 * `Intl.DateTimeFormat`, so CET and CEST both round-trip correctly.
 *
 * Emits `±HH:MM` rather than `Z` so the value satisfies the canonical
 * writer schema (`DateTimeAmsterdam` — `libs/api-contracts/src/shared/datetime.ts`);
 * a UTC `Z` suffix would be rejected by the backend on draft save.
 */
export function fromDatetimeLocalValue(value: string | null | undefined): string | null {
  if (!value) return null;
  const match = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::\d{2}(?:\.\d+)?)?$/.exec(value);
  if (!match) return null;

  const [, y, m, d, h, min] = match;
  const targetWallclockUtcMs = Date.UTC(
    Number(y), Number(m) - 1, Number(d), Number(h), Number(min),
  );
  // Converge on the correct UTC instant in two passes. A single offset
  // sample is wrong around DST transitions because the offset used to
  // compute the first guess differs from the offset at the computed
  // instant. Two passes give the exact answer for any non-gap input;
  // for gap inputs (e.g. 02:30 on spring-forward day in Amsterdam), the
  // result snaps to a valid wall-clock instead of drifting by an hour.
  let utcGuess = targetWallclockUtcMs;
  let offsetMinutes = 0;
  for (let pass = 0; pass < 2; pass++) {
    const parts = decodeZonedDate(new Date(utcGuess), VENUE_TIMEZONE);
    const zonedAsUtcMs = Date.UTC(
      parts.year, parts.month - 1, parts.day, parts.hour, parts.minute,
    );
    const offsetMs = zonedAsUtcMs - utcGuess;
    offsetMinutes = Math.round(offsetMs / 60_000);
    utcGuess = targetWallclockUtcMs - offsetMs;
  }
  const wallParts = decodeZonedDate(new Date(utcGuess), VENUE_TIMEZONE);
  const pad = (n: number) => String(n).padStart(2, '0');
  const absMinutes = Math.abs(offsetMinutes);
  const sign = offsetMinutes >= 0 ? '+' : '-';
  const offsetStr = `${sign}${pad(Math.floor(absMinutes / 60))}:${pad(absMinutes % 60)}`;
  return (
    `${wallParts.year}-${pad(wallParts.month)}-${pad(wallParts.day)}` +
    `T${pad(wallParts.hour)}:${pad(wallParts.minute)}:00${offsetStr}`
  );
}

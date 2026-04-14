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

export function formatTime(isoString: string): string {
  const date = new Date(isoString);
  return date.toLocaleTimeString('en-US', {
    hour: 'numeric',
    minute: '2-digit',
  });
}

export function formatTime2Digit(isoString: string): string {
  const date = new Date(isoString);
  return date.toLocaleTimeString('en-US', {
    hour: '2-digit',
    minute: '2-digit',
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
 * "23:00" — 24-hour HH:MM in UTC. Used by the schedule module where times
 * need a mono-friendly compact rendering independent of the user's locale.
 */
export function formatTime24h(isoString: string): string {
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return '';
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${pad(date.getUTCHours())}:${pad(date.getUTCMinutes())}`;
}

export interface FormattedTimeRange {
  startTime: string;
  endTime: string;
  /** true when the stop falls on a later UTC calendar day than the start. */
  crossesMidnight: boolean;
}

export function formatTimeRange24h(start: string, stop: string): FormattedTimeRange {
  const startDay = utcDayIndex(start);
  const stopDay = utcDayIndex(stop);
  return {
    startTime: formatTime24h(start),
    endTime: formatTime24h(stop),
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
  const month = date.toLocaleDateString('en-US', { month: 'short', timeZone: 'UTC' });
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
    const month = date.toLocaleDateString('en-US', { month: 'short', timeZone: 'UTC' });
    return `${weekday} ${day} ${month}`;
  }
  return `${weekday} ${day}`;
}

/**
 * Weekday-range label for a uniform multi-day run. Short form ("Wed – Sat")
 * when the span is ≤ 7 days; long form ("Wed 9 – Tue 15") when longer, so the
 * reader can still orient.
 */
export function formatDayRangeLabel(firstIso: string, lastIso: string): string {
  const first = toUtcDateForDisplay(firstIso);
  const last = toUtcDateForDisplay(lastIso);
  if (Number.isNaN(first.getTime()) || Number.isNaN(last.getTime())) return '';
  const firstWday = first.toLocaleDateString('en-US', { weekday: 'short', timeZone: 'UTC' });
  const lastWday = last.toLocaleDateString('en-US', { weekday: 'short', timeZone: 'UTC' });
  const firstDay = utcDayIndex(firstIso);
  const lastDay = utcDayIndex(lastIso);
  const span = Number.isFinite(firstDay) && Number.isFinite(lastDay) ? lastDay - firstDay : 0;
  if (span > 6) {
    return `${firstWday} ${first.getUTCDate()} – ${lastWday} ${last.getUTCDate()}`;
  }
  return `${firstWday} – ${lastWday}`;
}

/**
 * "Dec 9 – 13" when single-month, "Nov 29 – Dec 3" when the range crosses a
 * month boundary. Used by the summary line for multi-date shapes.
 */
export function formatMonthDayRange(firstIso: string, lastIso: string): string {
  const first = toUtcDateForDisplay(firstIso);
  const last = toUtcDateForDisplay(lastIso);
  if (Number.isNaN(first.getTime()) || Number.isNaN(last.getTime())) return '';
  const firstMonth = first.toLocaleDateString('en-US', { month: 'short', timeZone: 'UTC' });
  const lastMonth = last.toLocaleDateString('en-US', { month: 'short', timeZone: 'UTC' });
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

/** Convert an ISO datetime string to the YYYY-MM-DDTHH:mm format expected by <input type="datetime-local">. */
export function toDatetimeLocalValue(iso: string | null | undefined): string {
  if (!iso) return '';
  try {
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return '';
    const pad = (n: number) => String(n).padStart(2, '0');
    return `${d.getUTCFullYear()}-${pad(d.getUTCMonth() + 1)}-${pad(d.getUTCDate())}T${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())}`;
  } catch { return ''; }
}

/** Interpret a datetime-local value as UTC and return an ISO-8601 string. */
export function fromDatetimeLocalValue(value: string | null | undefined): string | null {
  if (!value) return null;
  const match = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::\d{2}(?:\.\d+)?)?$/.exec(value);
  if (!match) return null;

  const [, year, month, day, hour, minute] = match;
  return new Date(
    Date.UTC(
      Number(year),
      Number(month) - 1,
      Number(day),
      Number(hour),
      Number(minute),
    ),
  ).toISOString();
}

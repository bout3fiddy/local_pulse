/**
 * Runs: one date range for an event that is on for weeks or months.
 *
 * A run is a `{start, stop}` range with `weekdays`: it takes place on those
 * weekdays from the day of `start` to the day of `stop`, except on the days in
 * `except`, beginning each time at the clock time of `start`. A show with other
 * times at weekends is two runs side by side.
 *
 * A long range without `weekdays` is only a period. Its opening days are not
 * known, so it is never claimed to be on for a given day in between.
 */

export const RUN_TIMEZONE = "Europe/Amsterdam";
/** How far ahead a run is worked out into days. */
export const RUN_HORIZON_DAYS = 400;

const DAY_MS = 86_400_000;
const DAY_KEY = /^\d{4}-\d{2}-\d{2}$/;
const ICAL_DAYS = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"] as const;

export interface RunRange {
  readonly start: string;
  readonly stop?: string | null;
  /** ISO weekdays, Monday = 1 to Sunday = 7. */
  readonly weekdays?: readonly number[] | null;
  /** Days (`YYYY-MM-DD`) inside the run on which it does not take place. */
  readonly except?: readonly string[] | null;
}

export interface RunOccurrence {
  readonly day: string;
  /** The start as an ISO instant, or just the day when the range has no time. */
  readonly start: string;
}

const zoned = new Intl.DateTimeFormat("en-GB", {
  timeZone: RUN_TIMEZONE,
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

function wallClock(date: Date): { day: string; time: string; asUtc: number } {
  const p = Object.fromEntries(zoned.formatToParts(date).map((x) => [x.type, x.value]));
  const day = `${p.year}-${p.month}-${p.day}`;
  const time = `${p.hour}:${p.minute}`;
  return { day, time, asUtc: Date.parse(`${day}T${time}:00Z`) };
}

function split(value: string): { day: string; time: string | null } | null {
  if (DAY_KEY.test(value)) return { day: value, time: null };
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return null;
  const { day, time } = wallClock(date);
  return { day, time };
}

/** The instant at which the clocks show this day and time. */
function toInstant(day: string, time: string): string {
  const wall = Date.parse(`${day}T${time}:00Z`);
  const offset = (at: number) => wallClock(new Date(at)).asUtc - at;
  const guess = wall - offset(wall);
  return new Date(wall - offset(guess)).toISOString();
}

function addDays(day: string, count: number): string {
  return new Date(Date.parse(`${day}T00:00:00Z`) + count * DAY_MS).toISOString().slice(0, 10);
}

function isoWeekday(day: string): number {
  return new Date(`${day}T00:00:00Z`).getUTCDay() || 7;
}

/** The calendar day (`YYYY-MM-DD`) of an instant, by default today. */
export function runDayKey(now: Date = new Date()): string {
  return wallClock(now).day;
}

export function isRun(range: RunRange): boolean {
  return Boolean(range.stop && Array.isArray(range.weekdays) && range.weekdays.length > 0);
}

interface RunBounds {
  readonly firstDay: string;
  readonly lastDay: string;
  /** Start time on the clock, `null` when unknown. */
  readonly time: string | null;
}

export function runBounds(range: RunRange): RunBounds | null {
  const start = split(range.start);
  const stop = range.stop ? split(range.stop) : null;
  if (!isRun(range) || !start || !stop || stop.day < start.day) return null;
  return { firstDay: start.day, lastDay: stop.day, time: start.time };
}

/** The days a run takes place, from `from` (default: its first day), at most a horizon ahead. */
export function runOccurrences(range: RunRange, from?: string): RunOccurrence[] {
  const bounds = runBounds(range);
  if (!bounds) return [];
  const { firstDay, lastDay, time } = bounds;
  const weekdays = new Set(range.weekdays);
  const except = new Set(range.except ?? []);
  const first = from && from > firstDay ? from : firstDay;
  const horizon = addDays(first, RUN_HORIZON_DAYS);
  const last = lastDay < horizon ? lastDay : horizon;
  const out: RunOccurrence[] = [];
  for (let day = first; day <= last; day = addDays(day, 1)) {
    if (!weekdays.has(isoWeekday(day)) || except.has(day)) continue;
    out.push({ day, start: time ? toInstant(day, time) : day });
  }
  return out;
}

/** The first start from `from` on across several ranges, runs only. */
export function nextRunStart(ranges: readonly RunRange[], from: string): string | null {
  const starts = ranges.flatMap((range) => runOccurrences(range, from).slice(0, 1));
  starts.sort((a, b) => a.day.localeCompare(b.day) || a.start.localeCompare(b.start));
  return starts[0]?.start ?? null;
}

/** RFC 5545 `RRULE` and `EXDATE` values for a run, seen from its occurrence `first`. */
export function runToIcal(
  range: RunRange,
  first: RunOccurrence,
): { rrule: string; exdates: string[] } | null {
  const bounds = runBounds(range);
  if (!bounds) return null;
  const stamp = (iso: string) => iso.replace(/[-:]|\.\d{3}/g, "");
  const at = (day: string) => stamp(bounds.time ? toInstant(day, bounds.time) : day);
  const byday = [...(range.weekdays ?? [])].sort((a, b) => a - b).map((d) => ICAL_DAYS[d - 1]);
  return {
    rrule: `FREQ=WEEKLY;BYDAY=${byday.join(",")};UNTIL=${at(bounds.lastDay)}`,
    exdates: (range.except ?? []).filter((day) => day > first.day).map(at),
  };
}

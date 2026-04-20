import type { EventDateRange } from "@localpulse/api-contracts";
import { VENUE_TIMEZONE, zonedDayIndex } from "./date";

const ZONED_HM_FORMATTER = new Intl.DateTimeFormat('en-US', {
  timeZone: VENUE_TIMEZONE,
  hour: '2-digit',
  minute: '2-digit',
  hour12: false,
});

function zonedHourMinute(date: Date): string {
  const parts = Object.fromEntries(
    ZONED_HM_FORMATTER.formatToParts(date).map((p) => [p.type, p.value]),
  );
  const hour = parts.hour === '24' ? '00' : parts.hour;
  return `${hour}:${parts.minute}`;
}

/**
 * Classification of how an event's date data should be displayed.
 *
 * Derived purely from the shape of `event_datetime_ranges`; no user
 * classification. The display layer (ScheduleModule) picks a layout per shape.
 */
export type DateShape =
  | { kind: "tba" }
  | { kind: "single"; start: string }
  | { kind: "time-range"; start: string; stop: string }
  | { kind: "same-day-slots"; slots: EventDateRange[] }
  | { kind: "multi-day"; ranges: EventDateRange[] }
  | { kind: "cluster"; ranges: EventDateRange[] };

function sortByStart(ranges: EventDateRange[]): EventDateRange[] {
  return [...ranges]
    .filter((r) => typeof r?.start === "string" && r.start.length > 0)
    .sort((a, b) => new Date(a.start).getTime() - new Date(b.start).getTime());
}

function dedupeIdenticalSlots(ranges: EventDateRange[]): EventDateRange[] {
  const seen = new Set<string>();
  const out: EventDateRange[] = [];
  for (const r of ranges) {
    const key = `${r.start}|${r.stop ?? ""}`;
    if (seen.has(key)) continue;
    seen.add(key);
    out.push(r);
  }
  return out;
}

/**
 * Number of unique venue-timezone calendar days covered by these ranges'
 * starts. Non-parseable starts are skipped. Returns 0 for null/empty.
 *
 * Used to label "(N dates)" in summaries and "+N" pips — both measure
 * distinct calendar days, never raw slot count.
 */
export function uniqueZonedDayCount(
  ranges: EventDateRange[] | null | undefined,
): number {
  if (!ranges || ranges.length === 0) return 0;
  const days = new Set<number>();
  for (const r of ranges) {
    if (typeof r?.start !== "string" || r.start.length === 0) continue;
    const day = zonedDayIndex(r.start);
    if (Number.isFinite(day)) days.add(day);
  }
  return days.size;
}

/**
 * Whether the provided ranges form a contiguous run of calendar days
 * (each adjacent pair differs by exactly 1 calendar day in the venue
 * timezone — matches how the schedule labels render the days).
 */
function areConsecutiveCalendarDays(ranges: EventDateRange[]): boolean {
  if (ranges.length < 2) return true;
  for (let i = 1; i < ranges.length; i++) {
    const prev = zonedDayIndex(ranges[i - 1].start);
    const curr = zonedDayIndex(ranges[i].start);
    if (!Number.isFinite(prev) || !Number.isFinite(curr)) return false;
    if (curr - prev !== 1) return false;
  }
  return true;
}

function classifySingle(only: EventDateRange): DateShape {
  if (!only?.start) return { kind: "tba" };
  if (only.stop && only.stop !== only.start) {
    return { kind: "time-range", start: only.start, stop: only.stop };
  }
  return { kind: "single", start: only.start };
}

export function deriveDateShape(
  ranges: EventDateRange[] | null | undefined,
): DateShape {
  if (!ranges || ranges.length === 0) {
    return { kind: "tba" };
  }

  if (ranges.length === 1) {
    return classifySingle(ranges[0]);
  }

  const sorted = sortByStart(ranges);
  if (sorted.length === 0) return { kind: "tba" };

  const deduped = dedupeIdenticalSlots(sorted);
  if (deduped.length === 1) {
    return classifySingle(deduped[0]);
  }

  const uniqueDays = uniqueZonedDayCount(deduped);
  if (uniqueDays === 1 && deduped.every((r) => Number.isFinite(zonedDayIndex(r.start)))) {
    return { kind: "same-day-slots", slots: deduped };
  }

  if (areConsecutiveCalendarDays(deduped)) {
    return { kind: "multi-day", ranges: deduped };
  }

  return { kind: "cluster", ranges: deduped };
}

/**
 * Count of additional unique calendar days beyond the primary one (for the
 * "+N" pip). Counts unique venue-timezone days, never raw slot/list length,
 * so an event with two slots on one day reports 0 extras.
 *
 * Prefers `event_datetime_ranges` when available; falls back to the flat
 * `event_datetimes` list for consumers (poster cards) that only receive it.
 */
export function extraDateCount(
  ranges: EventDateRange[] | null | undefined,
  fallbackDatetimes?: string[] | null,
): number {
  if (ranges && ranges.length > 0) {
    return Math.max(0, uniqueZonedDayCount(ranges) - 1);
  }
  if (fallbackDatetimes && fallbackDatetimes.length > 0) {
    const days = new Set<number>();
    for (const iso of fallbackDatetimes) {
      if (typeof iso !== "string" || iso.length === 0) continue;
      const day = zonedDayIndex(iso);
      if (Number.isFinite(day)) days.add(day);
    }
    return Math.max(0, days.size - 1);
  }
  return 0;
}

/**
 * A group of consecutive multi-day ranges that share the same wall-clock time
 * signature (same UTC start HH:MM, same stop HH:MM, same overnight-or-not).
 * Groups of size >= 2 collapse into a single "uniform" row in the display;
 * groups of size 1 render as their own row and naturally stand out as the
 * "different" night — no red text or chip required.
 */
export interface MultiDayGroup {
  ranges: EventDateRange[];
  kind: "uniform" | "single";
}

function timeSignature(range: EventDateRange): string {
  const start = new Date(range.start);
  if (Number.isNaN(start.getTime())) return "invalid";
  const startKey = zonedHourMinute(start);
  if (!range.stop) return `${startKey}|open`;
  const stop = new Date(range.stop);
  if (Number.isNaN(stop.getTime())) return `${startKey}|invalid`;
  const stopKey = zonedHourMinute(stop);
  const startDay = zonedDayIndex(range.start);
  const stopDay = zonedDayIndex(range.stop);
  const overnight =
    Number.isFinite(startDay) && Number.isFinite(stopDay) && stopDay > startDay;
  return `${startKey}|${stopKey}|${overnight ? "o" : "s"}`;
}

/**
 * How many rows a ScheduleRows render of `ranges` would produce — multi-day
 * uses grouped count, cluster uses raw range count, everything else is zero.
 * Used by ScheduleSummary to decide whether to show the Show-dates toggle.
 */
export function countScheduleRows(ranges: EventDateRange[] | null | undefined): number {
  const shape = deriveDateShape(ranges);
  if (shape.kind === "same-day-slots") return shape.slots.length;
  if (shape.kind === "multi-day") return groupMultiDayRuns(shape.ranges).length;
  if (shape.kind === "cluster") return shape.ranges.length;
  return 0;
}

/**
 * Fold consecutive multi-day ranges with identical time signatures into
 * groups. Caller passes sorted ranges (deriveDateShape's multi-day branch
 * already guarantees sort order).
 */
export function groupMultiDayRuns(ranges: EventDateRange[]): MultiDayGroup[] {
  const groups: MultiDayGroup[] = [];
  let current: EventDateRange[] = [];
  let currentSig: string | null = null;
  for (const range of ranges) {
    const sig = timeSignature(range);
    if (sig === currentSig) {
      current.push(range);
    } else {
      if (current.length > 0) {
        groups.push({ ranges: current, kind: current.length > 1 ? "uniform" : "single" });
      }
      current = [range];
      currentSig = sig;
    }
  }
  if (current.length > 0) {
    groups.push({ ranges: current, kind: current.length > 1 ? "uniform" : "single" });
  }
  return groups;
}

import type { EventDateRange } from "@/types/event";
import { utcDayIndex } from "./date";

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
  | { kind: "multi-day"; ranges: EventDateRange[] }
  | { kind: "cluster"; ranges: EventDateRange[] };

function sortByStart(ranges: EventDateRange[]): EventDateRange[] {
  return [...ranges]
    .filter((r) => typeof r?.start === "string" && r.start.length > 0)
    .sort((a, b) => new Date(a.start).getTime() - new Date(b.start).getTime());
}

/**
 * Whether the provided ranges form a contiguous run of calendar days
 * (each adjacent pair differs by exactly 1 calendar day in UTC).
 */
function areConsecutiveCalendarDays(ranges: EventDateRange[]): boolean {
  if (ranges.length < 2) return true;
  for (let i = 1; i < ranges.length; i++) {
    const prev = utcDayIndex(ranges[i - 1].start);
    const curr = utcDayIndex(ranges[i].start);
    if (!Number.isFinite(prev) || !Number.isFinite(curr)) return false;
    if (curr - prev !== 1) return false;
  }
  return true;
}

export function deriveDateShape(
  ranges: EventDateRange[] | null | undefined,
): DateShape {
  if (!ranges || ranges.length === 0) {
    return { kind: "tba" };
  }

  if (ranges.length === 1) {
    const only = ranges[0];
    if (!only?.start) return { kind: "tba" };
    if (only.stop && only.stop !== only.start) {
      return { kind: "time-range", start: only.start, stop: only.stop };
    }
    return { kind: "single", start: only.start };
  }

  const sorted = sortByStart(ranges);
  if (sorted.length === 0) return { kind: "tba" };

  if (areConsecutiveCalendarDays(sorted)) {
    return { kind: "multi-day", ranges: sorted };
  }

  return { kind: "cluster", ranges: sorted };
}

/**
 * Count of additional occurrences beyond the primary one (for the "+N" pip).
 *
 * Prefers `event_datetime_ranges.length - 1` when ranges are available.
 * Falls back to `event_datetimes.length - 1` for consumers (poster cards)
 * that only receive the flat datetimes array.
 */
export function extraDateCount(
  ranges: EventDateRange[] | null | undefined,
  fallbackDatetimes?: string[] | null,
): number {
  if (ranges && ranges.length > 0) {
    return Math.max(0, ranges.length - 1);
  }
  if (fallbackDatetimes && fallbackDatetimes.length > 0) {
    return Math.max(0, fallbackDatetimes.length - 1);
  }
  return 0;
}

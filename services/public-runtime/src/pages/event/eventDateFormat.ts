import type { EventDateRange } from '@localpulse/api-contracts';
import { formatTime24h, getZonedDate, VENUE_TIMEZONE } from '@/utils/date';
import { hasSourceMidnightTime } from '@/utils/eventTime';
import {
  addDaysToKey,
  formatLongDayHeading,
  formatShortDayHeading,
  getMonthName,
  getZonedDayKey,
  parseDayKey,
} from '@/pages/catalog/catalogTimeUtils';

const DATE_ONLY_REGEX = /^\d{4}-\d{2}-\d{2}$/;
const MS_PER_24H = 24 * 60 * 60 * 1000;

export interface EventScheduleDisplay {
  hasDate: boolean;
  /** Which of `dateLines` is happening today, if any. */
  todayLineIndex: number | null;
  dateLines: string[];
  timeText: string | null;
  primaryDayKey: string | null;
  breadcrumbDateLabel: string | null;
}

interface NormalizedRange {
  start: string;
  stop: string | null;
  startKey: string;
  stopKey: string | null;
  startMs: number;
  isLongRun: boolean;
  timeText: string | null;
  startHour: number | null;
}

function hasExplicitStartTime(iso: string): boolean {
  return !DATE_ONLY_REGEX.test(iso) && !hasSourceMidnightTime(iso);
}

function isLongRunRange(
  start: string,
  stop: string | null | undefined,
  startKey: string,
  stopKey: string | null,
): boolean {
  if (!stop || !stopKey) return false;
  if (DATE_ONLY_REGEX.test(start) && DATE_ONLY_REGEX.test(stop)) {
    return stopKey > startKey;
  }
  const startMs = new Date(start).getTime();
  const stopMs = new Date(stop).getTime();
  if (!Number.isFinite(startMs) || !Number.isFinite(stopMs)) return false;
  return stopMs - startMs >= MS_PER_24H;
}

function formatSingleTime(start: string, stop: string | null | undefined): string | null {
  if (!hasExplicitStartTime(start)) return null;
  const startTime = formatTime24h(start);
  if (!startTime) return null;

  if (stop && stop !== start && !DATE_ONLY_REGEX.test(stop)) {
    const startMs = new Date(start).getTime();
    const stopMs = new Date(stop).getTime();
    if (Number.isFinite(startMs) && Number.isFinite(stopMs) && stopMs > startMs) {
      const stopTime = formatTime24h(stop);
      if (stopTime && stopTime !== startTime) {
        return `${startTime} to ${stopTime}`;
      }
    }
  }

  return startTime;
}

function formatLongDateWithYear(dayKey: string, currentYear: number): string {
  const parts = parseDayKey(dayKey);
  if (!parts) return dayKey;
  const base = formatLongDayHeading(dayKey);
  return parts.year !== currentYear ? `${base} ${parts.year}` : base;
}

function formatShortDateWithYear(dayKey: string, currentYear: number): string {
  const parts = parseDayKey(dayKey);
  if (!parts) return dayKey;
  const base = formatShortDayHeading(dayKey);
  return parts.year !== currentYear ? `${base} ${parts.year}` : base;
}

function formatDateRangeText(
  startKey: string,
  endKey: string,
  currentYear: number,
): string {
  const start = parseDayKey(startKey);
  const end = parseDayKey(endKey);
  if (!start || !end) return `${startKey} to ${endKey}`;

  if (start.year !== end.year) {
    return `${start.day} ${getMonthName(start.month, false)} ${start.year} to ${end.day} ${getMonthName(end.month, false)} ${end.year}`;
  }

  const yearSuffix = start.year !== currentYear ? ` ${start.year}` : '';
  if (start.month === end.month) {
    return `${start.day} to ${end.day} ${getMonthName(end.month, false)}${yearSuffix}`;
  }
  return `${start.day} ${getMonthName(start.month, false)} to ${end.day} ${getMonthName(end.month, false)}${yearSuffix}`;
}

function normalizeRanges(ranges: EventDateRange[] | null | undefined): NormalizedRange[] {
  if (!ranges || ranges.length === 0) return [];

  const seen = new Set<string>();
  const normalized: NormalizedRange[] = [];

  for (const r of ranges) {
    if (!r?.start || typeof r.start !== 'string') continue;
    const startKey = getZonedDayKey(r.start, VENUE_TIMEZONE);
    if (!startKey) continue;

    const stop = typeof r.stop === 'string' && r.stop.trim() ? r.stop : null;
    const key = `${r.start}|${stop ?? ''}`;
    if (seen.has(key)) continue;
    seen.add(key);

    const stopKey = stop ? getZonedDayKey(stop, VENUE_TIMEZONE) : null;
    const isLongRun = isLongRunRange(r.start, stop, startKey, stopKey);
    const parsedStartMs = DATE_ONLY_REGEX.test(r.start)
      ? Date.parse(`${r.start}T00:00:00Z`)
      : new Date(r.start).getTime();
    const startMs = Number.isFinite(parsedStartMs) ? parsedStartMs : 0;

    const zonedStart = hasExplicitStartTime(r.start)
      ? getZonedDate(r.start, VENUE_TIMEZONE)
      : null;

    normalized.push({
      start: r.start,
      stop,
      startKey,
      stopKey,
      startMs,
      isLongRun,
      timeText: isLongRun ? null : formatSingleTime(r.start, stop),
      startHour: zonedStart ? zonedStart.hour : null,
    });
  }

  normalized.sort((a, b) => {
    if (a.startKey !== b.startKey) return a.startKey.localeCompare(b.startKey);
    return a.startMs - b.startMs;
  });

  return normalized;
}

function isRangeActiveToday(range: NormalizedRange, todayKey: string): boolean {
  if (range.startKey === todayKey) return true;
  if (range.isLongRun && range.stopKey) {
    return range.startKey <= todayKey && todayKey <= range.stopKey;
  }
  return false;
}

function pickPrimaryDayKey(ranges: NormalizedRange[], todayKey: string): string {
  for (const r of ranges) {
    if (r.isLongRun && r.stopKey && r.startKey <= todayKey && todayKey <= r.stopKey) {
      return todayKey;
    }
    if (r.startKey >= todayKey) return r.startKey;
  }
  return ranges[0]!.startKey;
}

function areConsecutiveDays(ranges: NormalizedRange[]): boolean {
  if (ranges.length < 2) return false;
  for (let i = 1; i < ranges.length; i += 1) {
    if (addDaysToKey(ranges[i - 1]!.startKey, 1) !== ranges[i]!.startKey) {
      return false;
    }
  }
  return true;
}

export function formatEventSchedule(
  ranges: EventDateRange[] | null | undefined,
  now: Date = new Date(),
): EventScheduleDisplay {
  const normalized = normalizeRanges(ranges);
  if (normalized.length === 0) {
    return {
      hasDate: false,
      todayLineIndex: null,
      dateLines: ['Date not announced'],
      timeText: null,
      primaryDayKey: null,
      breadcrumbDateLabel: null,
    };
  }

  const todayKey = getZonedDayKey(now, VENUE_TIMEZONE) ?? normalized[0]!.startKey;
  const currentYear = parseDayKey(todayKey)?.year ?? new Date().getUTCFullYear();
  const todayRange = normalized.find((r) => isRangeActiveToday(r, todayKey));
  const onlyLineIndex = todayRange ? 0 : null;
  const primaryDayKey = pickPrimaryDayKey(normalized, todayKey);
  const breadcrumbDateLabel = formatShortDateWithYear(primaryDayKey, currentYear);

  // 1. Single entry (single date, overnight < 24h, or multi-day run >= 24h)
  if (normalized.length === 1) {
    const only = normalized[0]!;
    if (only.isLongRun && only.stopKey) {
      return {
        hasDate: true,
        todayLineIndex: onlyLineIndex,
        dateLines: [formatDateRangeText(only.startKey, only.stopKey, currentYear)],
        timeText: null,
        primaryDayKey,
        breadcrumbDateLabel,
      };
    }
    return {
      hasDate: true,
      todayLineIndex: onlyLineIndex,
      dateLines: [formatLongDateWithYear(only.startKey, currentYear)],
      timeText: only.timeText,
      primaryDayKey,
      breadcrumbDateLabel,
    };
  }

  // 2. Multiple slots on the exact same calendar day (and none is a long run)
  const uniqueDayKeys = [...new Set(normalized.map((r) => r.startKey))];
  if (uniqueDayKeys.length === 1 && normalized.every((r) => !r.isLongRun)) {
    const times = [...new Set(normalized.map((r) => r.timeText).filter((t): t is string => Boolean(t)))];
    return {
      hasDate: true,
      todayLineIndex: onlyLineIndex,
      dateLines: [formatLongDateWithYear(uniqueDayKeys[0]!, currentYear)],
      timeText: times.length > 0 ? times.join(', ') : null,
      primaryDayKey,
      breadcrumbDateLabel,
    };
  }

  // 3. Consecutive calendar days with uniform time
  const hasAnyLongRun = normalized.some((r) => r.isLongRun);
  const firstTime = normalized[0]!.timeText;
  const allSameTime = normalized.every((r) => r.timeText === firstTime);

  if (!hasAnyLongRun && areConsecutiveDays(normalized) && allSameTime) {
    const first = normalized[0]!;
    const last = normalized[normalized.length - 1]!;
    const rangeLabel = formatDateRangeText(first.startKey, last.startKey, currentYear);
    const isDaytime =
      first.startHour === null || (first.startHour >= 5 && first.startHour < 17);
    const unit = isDaytime ? 'days' : 'nights';
    return {
      hasDate: true,
      todayLineIndex: onlyLineIndex,
      dateLines: [`${rangeLabel}, ${normalized.length} ${unit}`],
      timeText: firstTime,
      primaryDayKey,
      breadcrumbDateLabel,
    };
  }

  // 4. Scattered dates (or consecutive dates with varying times)
  if (!hasAnyLongRun && allSameTime && firstTime) {
    const lineFor = (r: NormalizedRange) => formatLongDateWithYear(r.startKey, currentYear);
    const lines = [...new Set(normalized.map(lineFor))];
    return {
      hasDate: true,
      todayLineIndex: todayRange ? lines.indexOf(lineFor(todayRange)) : null,
      dateLines: lines,
      timeText: firstTime,
      primaryDayKey,
      breadcrumbDateLabel,
    };
  }

  const lineFor = (r: NormalizedRange) => {
    if (r.isLongRun && r.stopKey) {
      return formatDateRangeText(r.startKey, r.stopKey, currentYear);
    }
    const label = formatLongDateWithYear(r.startKey, currentYear);
    return r.timeText ? `${label}, ${r.timeText}` : label;
  };
  const lines = [...new Set(normalized.map(lineFor))];

  return {
    hasDate: true,
    todayLineIndex: todayRange ? lines.indexOf(lineFor(todayRange)) : null,
    dateLines: lines,
    timeText: null,
    primaryDayKey,
    breadcrumbDateLabel,
  };
}

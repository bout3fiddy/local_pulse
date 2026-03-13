export type DurationUnit = "m" | "h" | "d" | "w";
export type WindowStrategy = "complete" | "explicit" | "not-applicable";

export interface ParsedDuration {
  raw: string;
  count: number;
  unit: DurationUnit;
}

export interface WindowInput {
  last?: string;
  since?: string;
  until?: string;
  compare: "none" | "previous";
  timezone: string;
  now?: Date;
}

export interface ResolvedWindow {
  start: Date;
  end: Date;
  timezone: string;
  label: string;
  strategy: Exclude<WindowStrategy, "not-applicable">;
}

export interface WindowResolution {
  primary: ResolvedWindow | null;
  compare: ResolvedWindow | null;
}

interface ZonedParts {
  year: number;
  month: number;
  day: number;
  hour: number;
  minute: number;
  second: number;
  weekday: number;
}

const WEEKDAY_MAP: Record<string, number> = {
  Mon: 1,
  Tue: 2,
  Wed: 3,
  Thu: 4,
  Fri: 5,
  Sat: 6,
  Sun: 7,
};

const FORMATTER_CACHE = new Map<string, Intl.DateTimeFormat>();

function getFormatter(timezone: string): Intl.DateTimeFormat {
  const cached = FORMATTER_CACHE.get(timezone);
  if (cached) {
    return cached;
  }

  const formatter = new Intl.DateTimeFormat("en-US", {
    timeZone: timezone,
    weekday: "short",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  });
  FORMATTER_CACHE.set(timezone, formatter);
  return formatter;
}

function getZonedParts(date: Date, timezone: string): ZonedParts {
  const parts = getFormatter(timezone).formatToParts(date);
  const values = Object.fromEntries(parts.map((part) => [part.type, part.value]));

  return {
    year: Number(values.year),
    month: Number(values.month),
    day: Number(values.day),
    hour: Number(values.hour),
    minute: Number(values.minute),
    second: Number(values.second),
    weekday: WEEKDAY_MAP[values.weekday] ?? 0,
  };
}

function parseIsoDate(value: string, label: string): Date {
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) {
    throw new Error(`${label} must be a valid ISO-8601 timestamp`);
  }

  return parsed;
}

export function parseDuration(raw: string): ParsedDuration {
  const match = /^(?<count>[1-9]\d*)(?<unit>[mhdw])$/.exec(raw.trim());
  if (!match?.groups) {
    throw new Error("--last must look like 5h, 24h, 7d, or 4w");
  }

  return {
    raw,
    count: Number(match.groups.count),
    unit: match.groups.unit as DurationUnit,
  };
}

function findBoundary(date: Date, timezone: string, unit: DurationUnit): Date {
  const cursor = new Date(date.getTime());
  cursor.setUTCSeconds(0, 0);

  if (unit === "m") {
    return cursor;
  }

  for (let index = 0; index < 11_000; index += 1) {
    const zoned = getZonedParts(cursor, timezone);

    const isBoundary =
      (unit === "h" && zoned.minute === 0) ||
      (unit === "d" && zoned.hour === 0 && zoned.minute === 0) ||
      (unit === "w" &&
        zoned.weekday === 1 &&
        zoned.hour === 0 &&
        zoned.minute === 0);

    if (isBoundary) {
      return cursor;
    }

    cursor.setTime(cursor.getTime() - 60_000);
  }

  throw new Error(`Unable to resolve a ${unit} boundary in timezone ${timezone}`);
}

function stepBack(boundary: Date, unit: DurationUnit, timezone: string, count: number): Date {
  if (unit === "m") {
    return new Date(boundary.getTime() - count * 60_000);
  }

  if (unit === "h") {
    return new Date(boundary.getTime() - count * 3_600_000);
  }

  let cursor = new Date(boundary.getTime());
  for (let index = 0; index < count; index += 1) {
    cursor = findBoundary(new Date(cursor.getTime() - 60_000), timezone, unit);
  }

  return cursor;
}

function renderLabel(start: Date, end: Date, timezone: string): string {
  return `${start.toISOString()} -> ${end.toISOString()} (${timezone})`;
}

function resolveLastWindow(last: string, timezone: string, now: Date): ResolvedWindow {
  const duration = parseDuration(last);
  const end = findBoundary(now, timezone, duration.unit);
  const start = stepBack(end, duration.unit, timezone, duration.count);

  return {
    start,
    end,
    timezone,
    label: renderLabel(start, end, timezone),
    strategy: "complete",
  };
}

function resolveExplicitWindow(since: string, until: string | undefined, timezone: string, now: Date): ResolvedWindow {
  const start = parseIsoDate(since, "--since");
  const end = until ? parseIsoDate(until, "--until") : now;

  if (start >= end) {
    throw new Error("--since must be earlier than --until");
  }

  return {
    start,
    end,
    timezone,
    label: renderLabel(start, end, timezone),
    strategy: "explicit",
  };
}

function resolvePreviousWindow(primary: ResolvedWindow, last: string | undefined, timezone: string): ResolvedWindow {
  if (primary.strategy === "complete" && last) {
    const duration = parseDuration(last);
    const compareEnd = primary.start;
    const compareStart = stepBack(compareEnd, duration.unit, timezone, duration.count);
    return {
      start: compareStart,
      end: compareEnd,
      timezone,
      label: renderLabel(compareStart, compareEnd, timezone),
      strategy: "complete",
    };
  }

  const shift = primary.end.getTime() - primary.start.getTime();
  const compareEnd = new Date(primary.start.getTime());
  const compareStart = new Date(compareEnd.getTime() - shift);
  return {
    start: compareStart,
    end: compareEnd,
    timezone,
    label: renderLabel(compareStart, compareEnd, timezone),
    strategy: primary.strategy,
  };
}

export function resolveWindow(input: WindowInput): WindowResolution {
  const now = input.now ?? new Date();

  if (input.last && (input.since || input.until)) {
    throw new Error("--last cannot be combined with --since or --until");
  }

  if (!input.last && !input.since && !input.until) {
    return { primary: null, compare: null };
  }

  if (!input.last && input.until && !input.since) {
    throw new Error("--until requires --since");
  }

  const primary = input.last
    ? resolveLastWindow(input.last, input.timezone, now)
    : resolveExplicitWindow(input.since ?? "", input.until, input.timezone, now);

  const compare =
    input.compare === "previous" ? resolvePreviousWindow(primary, input.last, input.timezone) : null;

  return { primary, compare };
}

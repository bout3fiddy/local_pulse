/**
 * Time-intent helpers.
 *
 * `today`    → `[local_midnight, local_midnight + 24h)` in UTC.
 * `weekend`  → `[Saturday 00:00 local, Monday 00:00 local)` in UTC.
 * `upcoming` → repository-side filter (handled in `search-service.ts`).
 */

export type TimeIntent = "today" | "weekend" | "upcoming";

export interface TimeWindow {
  readonly startUtc: Date;
  readonly endUtc: Date;
}

const WEEKDAY_FRIDAY = 5; // JS: 0=Sun, 5=Fri
const WEEKDAY_SATURDAY = 6;
const WEEKDAY_SUNDAY = 0;

/**
 * Validate / canonicalize an IANA timezone. Returns "UTC" when the input
 * is empty, or throws when the zone is unknown.
 */
export function resolveTimezoneName(tz: string | null | undefined): string {
  if (!tz) return "UTC";
  // Intl.DateTimeFormat throws RangeError on unknown zones in modern runtimes.
  try {
    const fmt = new Intl.DateTimeFormat("en-US", { timeZone: tz });
    return fmt.resolvedOptions().timeZone;
  } catch {
    throw new Error(`Invalid timezone: ${tz}`);
  }
}

interface LocalComponents {
  year: number;
  month: number; // 1-12
  day: number; // 1-31
  hour: number;
  minute: number;
  second: number;
  weekday: number; // 0=Sun .. 6=Sat (JS convention)
}

function localComponentsInZone(instant: Date, tz: string): LocalComponents {
  const dtf = new Intl.DateTimeFormat("en-US", {
    timeZone: tz,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    weekday: "short",
    hour12: false,
  });
  const parts = Object.fromEntries(
    dtf.formatToParts(instant).map((p) => [p.type, p.value]),
  );
  const weekdayMap: Record<string, number> = {
    Sun: 0,
    Mon: 1,
    Tue: 2,
    Wed: 3,
    Thu: 4,
    Fri: 5,
    Sat: 6,
  };
  const hourValue = parts.hour === "24" ? "00" : (parts.hour ?? "00");
  return {
    year: Number.parseInt(parts.year ?? "1970", 10),
    month: Number.parseInt(parts.month ?? "01", 10),
    day: Number.parseInt(parts.day ?? "01", 10),
    hour: Number.parseInt(hourValue, 10),
    minute: Number.parseInt(parts.minute ?? "0", 10),
    second: Number.parseInt(parts.second ?? "0", 10),
    weekday: weekdayMap[parts.weekday ?? "Sun"] ?? 0,
  };
}

/**
 * Convert local wall-clock components in `tz` back to a UTC `Date`.
 *
 * Handles DST by inverting: first pretend the components are UTC, then
 * measure the zone's offset at that UTC instant, then subtract. A second
 * pass re-measures the offset at the computed instant to catch the
 * spring-forward / fall-back flips on midnight.
 */
function zonedLocalToUtc(
  tz: string,
  year: number,
  month1: number,
  day: number,
): Date {
  const guess = Date.UTC(year, month1 - 1, day, 0, 0, 0, 0);
  const offsetMs = offsetAt(tz, guess);
  let utc = guess - offsetMs;
  const offsetMs2 = offsetAt(tz, utc);
  if (offsetMs2 !== offsetMs) utc = guess - offsetMs2;
  return new Date(utc);
}

function offsetAt(tz: string, utcMs: number): number {
  const parts = localComponentsInZone(new Date(utcMs), tz);
  const pretended = Date.UTC(
    parts.year,
    parts.month - 1,
    parts.day,
    parts.hour,
    parts.minute,
    parts.second,
    0,
  );
  return pretended - utcMs;
}

export function computeTimeWindow(
  intent: TimeIntent,
  opts: { timezone?: string | null; nowUtc?: Date },
): TimeWindow {
  if (intent === "upcoming") {
    // `upcoming` is represented as "start=now, end=unbounded" in the
    // repository layer; callers shouldn't hit this branch, but we emit
    // a sentinel far-future window rather than throw.
    const now = opts.nowUtc ?? new Date();
    // End is a far-future sentinel — the SQL side treats nulls, so callers
    // should filter this branch out before calling here.
    const farFuture = new Date(now.getTime() + 365 * 24 * 60 * 60 * 1000);
    return { startUtc: now, endUtc: farFuture };
  }

  const tz = resolveTimezoneName(opts.timezone ?? null);
  const now = opts.nowUtc ?? new Date();
  const local = localComponentsInZone(now, tz);

  if (intent === "today") {
    const startUtc = zonedLocalToUtc(tz, local.year, local.month, local.day);
    // DST-safe: derive tomorrow's local midnight via zonedLocalToUtc
    // rather than adding 24h to the start. Local days are 23 or 25
    // hours across DST flips, so fixed-ms arithmetic leaks an extra
    // hour into the next day (spring-forward) or drops one
    // (fall-back). `Date.UTC` auto-normalizes month/day overflow.
    const tomorrow = new Date(
      Date.UTC(local.year, local.month - 1, local.day + 1),
    );
    const endUtc = zonedLocalToUtc(
      tz,
      tomorrow.getUTCFullYear(),
      tomorrow.getUTCMonth() + 1,
      tomorrow.getUTCDate(),
    );
    return { startUtc, endUtc };
  }

  // intent === "weekend": Saturday 00:00 through Monday 00:00, local zone.
  let saturdayOffset: number;
  if (local.weekday <= WEEKDAY_FRIDAY && local.weekday !== WEEKDAY_SUNDAY) {
    saturdayOffset = WEEKDAY_SATURDAY - local.weekday;
  } else if (local.weekday === WEEKDAY_SATURDAY) {
    saturdayOffset = 0;
  } else {
    // Sunday — use the current weekend (yesterday was Saturday).
    saturdayOffset = -1;
  }

  // Shift the local date by `saturdayOffset` days and re-derive UTC midnight.
  const shifted = new Date(
    Date.UTC(local.year, local.month - 1, local.day + saturdayOffset),
  );
  const satParts = {
    year: shifted.getUTCFullYear(),
    month: shifted.getUTCMonth() + 1,
    day: shifted.getUTCDate(),
  };
  const startUtc = zonedLocalToUtc(tz, satParts.year, satParts.month, satParts.day);
  // DST-safe: end is Monday-local-midnight, two calendar days after
  // Saturday. Adding 48h would skew when DST transitions Sunday night.
  const monday = new Date(
    Date.UTC(satParts.year, satParts.month - 1, satParts.day + 2),
  );
  const endUtc = zonedLocalToUtc(
    tz,
    monday.getUTCFullYear(),
    monday.getUTCMonth() + 1,
    monday.getUTCDate(),
  );
  return { startUtc, endUtc };
}

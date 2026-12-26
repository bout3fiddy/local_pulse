// Default tz mirrors the frontend; callers may override via the second arg.

import type { Styles } from "./styles";

const DEFAULT_TZ = "Europe/Amsterdam";

export type BucketKey =
  | { kind: "past" }
  | { kind: "today" }
  | { kind: "tomorrow" }
  | { kind: "thisWeek" }
  | { kind: "nextWeek" }
  | { kind: "laterThisMonth" }
  | { kind: "month"; label: string }
  | { kind: "undated" };

const dtFmtCache = new Map<string, Intl.DateTimeFormat>();
function getDateTimeFmt(tz: string): Intl.DateTimeFormat {
  let f = dtFmtCache.get(tz);
  if (!f) {
    f = new Intl.DateTimeFormat("en-GB", {
      timeZone: tz,
      weekday: "short",
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
      timeZoneName: "short",
    });
    dtFmtCache.set(tz, f);
  }
  return f;
}

const dayFmtCache = new Map<string, Intl.DateTimeFormat>();
function getDayFmt(tz: string): Intl.DateTimeFormat {
  let f = dayFmtCache.get(tz);
  if (!f) {
    f = new Intl.DateTimeFormat("en-CA", {
      timeZone: tz,
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
    });
    dayFmtCache.set(tz, f);
  }
  return f;
}

const monthFmtCache = new Map<string, Intl.DateTimeFormat>();
function getMonthLabelFmt(tz: string, includeYear: boolean): Intl.DateTimeFormat {
  const key = `${tz}:${includeYear ? "y" : "n"}`;
  let f = monthFmtCache.get(key);
  if (!f) {
    f = new Intl.DateTimeFormat("en-GB", {
      timeZone: tz,
      month: "long",
      ...(includeYear ? { year: "numeric" } : {}),
    });
    monthFmtCache.set(key, f);
  }
  return f;
}

/**
 * Format an ISO datetime as venue-local, e.g. "Mon Apr 27 · 18:00 CEST".
 * Returns the input string verbatim if parsing fails so the caller never
 * silently drops bad data.
 */
export function formatVenueLocalDateTime(iso: string, tz: string = DEFAULT_TZ): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  const dateOnly = /^\d{4}-\d{2}-\d{2}$/.test(iso);
  const parts = getDateTimeFmt(tz).formatToParts(date);
  const get = (t: string): string => parts.find((p) => p.type === t)?.value ?? "";
  const day = `${get("weekday")} ${get("month")} ${get("day")}`;
  if (dateOnly) return `${day} · start time not found`;
  return `${day} · ${get("hour")}:${get("minute")} ${get("timeZoneName")}`;
}

/**
 * Calendar-day delta between `now` and `when` evaluated in the given
 * timezone. Crucial for bucketing: a 23:30 UTC event "today" must read
 * as Today, not Tomorrow, when rendered in Europe/Amsterdam.
 */
function dayDelta(now: Date, when: Date, tz: string): number {
  const fmt = getDayFmt(tz);
  const [ny, nm, nd] = fmt.format(now).split("-").map(Number);
  const [wy, wm, wd] = fmt.format(when).split("-").map(Number);
  const ms = Date.UTC(wy!, wm! - 1, wd!) - Date.UTC(ny!, nm! - 1, nd!);
  return Math.round(ms / 86_400_000);
}

export function bucketKeyFor(now: Date, when: Date, tz: string = DEFAULT_TZ): BucketKey {
  const delta = dayDelta(now, when, tz);
  // Past events (`--all` surfaces these). Group into a single "Earlier"
  // bucket; per-row dates carry the precise context. Future-tense
  // labels like "Later this month" / "<Month>" never apply here.
  if (delta < 0) return { kind: "past" };
  if (delta === 0) return { kind: "today" };
  if (delta === 1) return { kind: "tomorrow" };
  if (delta >= 2 && delta <= 6) return { kind: "thisWeek" };
  if (delta >= 7 && delta <= 13) return { kind: "nextWeek" };
  const ym = (d: Date): string => getDayFmt(tz).format(d).slice(0, 7); // "YYYY-MM"
  if (ym(now) === ym(when)) return { kind: "laterThisMonth" };
  const sameYear = getDayFmt(tz).format(now).slice(0, 4) === getDayFmt(tz).format(when).slice(0, 4);
  return { kind: "month", label: getMonthLabelFmt(tz, !sameYear).format(when) };
}

export function formatBucketHeader(key: BucketKey, styles: Styles): string {
  switch (key.kind) {
    case "past":
      return styles.section("Earlier");
    case "today":
      return styles.section("Today");
    case "tomorrow":
      return styles.section("Tomorrow");
    case "thisWeek":
      return styles.section("This week");
    case "nextWeek":
      return styles.section("Next week");
    case "laterThisMonth":
      return styles.section("Later this month");
    case "month":
      return styles.section(key.label);
    case "undated":
      return styles.section("Undated");
  }
}

const BUCKET_PRIORITY: Record<BucketKey["kind"], number> = {
  past: -1,
  today: 0,
  tomorrow: 1,
  thisWeek: 2,
  nextWeek: 3,
  laterThisMonth: 4,
  month: 5,
  undated: 6,
};

/**
 * Group items by date bucket and return them in calendar order.
 *
 * Each bucket's items are sorted asc by date (undated items appear
 * last within their bucket). Buckets themselves are sorted by a fixed
 * priority for the named slots (today / tomorrow / this week / …) and
 * by the bucket's earliest item date for "month" slots, so a search
 * response in relevance order still reads chronologically.
 */
export function bucketByDate<T>(
  items: readonly T[],
  getIso: (item: T) => string | null,
  now: Date = new Date(),
  tz: string = DEFAULT_TZ,
): Array<{ key: BucketKey; items: T[] }> {
  const buckets = new Map<string, { key: BucketKey; items: T[]; firstMs: number }>();
  for (const item of items) {
    const iso = getIso(item);
    const ms = iso ? new Date(iso).getTime() : Number.POSITIVE_INFINITY;
    const key: BucketKey =
      iso && Number.isFinite(ms) ? bucketKeyFor(now, new Date(iso), tz) : { kind: "undated" };
    const stableKey = key.kind === "month" ? `month:${key.label}` : key.kind;
    let bucket = buckets.get(stableKey);
    if (!bucket) {
      bucket = { key, items: [], firstMs: ms };
      buckets.set(stableKey, bucket);
    } else if (ms < bucket.firstMs) {
      bucket.firstMs = ms;
    }
    bucket.items.push(item);
  }

  for (const bucket of buckets.values()) {
    bucket.items.sort((a, b) => {
      const ai = getIso(a);
      const bi = getIso(b);
      const am = ai ? new Date(ai).getTime() : Number.POSITIVE_INFINITY;
      const bm = bi ? new Date(bi).getTime() : Number.POSITIVE_INFINITY;
      return am - bm;
    });
  }

  return Array.from(buckets.values())
    .sort((a, b) => {
      const ap = BUCKET_PRIORITY[a.key.kind];
      const bp = BUCKET_PRIORITY[b.key.kind];
      if (ap !== bp) return ap - bp;
      return a.firstMs - b.firstMs;
    })
    .map(({ key, items }) => ({ key, items }));
}

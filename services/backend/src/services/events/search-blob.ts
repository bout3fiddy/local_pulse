/**
 * Search-blob parsing helpers.
 *
 * Two extractors have a specific fallback contract
 * (participants → artists, tags → vibe_tags / mood_tags / style_tags).
 * Changing the precedence flips which field appears in summary payloads.
 */

import { isRun, nextRunStart, runDayKey, type EmbedUrlSummary, type EventDateRange } from "@localpulse/api-contracts";

import { getSettings } from "../../config/env";
import { htmlUnescape } from "./html-unescape";

export interface SearchBlobFields {
  title: string | null;
  venue_name: string | null;
  venue_city: string | null;
  venue_maps_url: string | null;
  performers: string[] | null;
  event_type: string | null;
  tags: string[];
  is_recurring: boolean;
  recurrence_pattern: string | null;
  is_multi_day: boolean;
  start_time_unknown: boolean;
  ticketing_url: string | null;
  embed_urls: EmbedUrlSummary[];
}

export type SearchBlob = Record<string, unknown>;

export function getSearchBlobList(blob: SearchBlob, key: string): string[] {
  const value = blob[key];
  if (!Array.isArray(value)) return [];
  return value.filter(
    (item): item is string => typeof item === "string" && item.length > 0,
  );
}

export function extractParticipants(blob: SearchBlob): string[] {
  const artists = getSearchBlobList(blob, "artists");
  if (artists.length > 0) return artists;
  return getSearchBlobList(blob, "participants");
}

export function extractEventType(blob: SearchBlob): string | null {
  const v = blob.event_type;
  return typeof v === "string" && v.length > 0 ? v : null;
}

export function extractTags(blob: SearchBlob): string[] {
  const primary = getSearchBlobList(blob, "tags");
  if (primary.length > 0) return primary;
  const merged: string[] = [];
  for (const key of ["vibe_tags", "mood_tags", "style_tags"]) {
    merged.push(...getSearchBlobList(blob, key));
  }
  if (merged.length === 0) return [];
  return Array.from(new Set(merged));
}

function unescapeOrNull(value: unknown): string | null {
  if (typeof value !== "string" || !value) return null;
  return htmlUnescape(value);
}

export function extractEmbedUrls(blob: SearchBlob): EmbedUrlSummary[] {
  const raw = blob.embed_urls;
  if (!Array.isArray(raw)) return [];
  const out: EmbedUrlSummary[] = [];
  for (const item of raw) {
    if (!item || typeof item !== "object") continue;
    const obj = item as Record<string, unknown>;
    const url = typeof obj.url === "string" ? obj.url : null;
    const platform = typeof obj.platform === "string" ? obj.platform : null;
    if (!url || !platform) continue;
    out.push({ url, platform });
  }
  return out;
}

export function extractSearchBlobFields(blob: SearchBlob): SearchBlobFields {
  const performers = extractParticipants(blob);
  return {
    title: unescapeOrNull(blob.title),
    venue_name: unescapeOrNull(blob.venue_name),
    venue_city: unescapeOrNull(blob.venue_city),
    venue_maps_url:
      typeof blob.venue_maps_url === "string" ? blob.venue_maps_url : null,
    performers:
      performers.length === 0
        ? null
        : performers.map((p) => htmlUnescape(p)),
    event_type: unescapeOrNull(extractEventType(blob)),
    tags: extractTags(blob),
    is_recurring: blob.is_recurring === true,
    recurrence_pattern:
      typeof blob.recurrence_pattern === "string"
        ? blob.recurrence_pattern
        : null,
    is_multi_day: blob.is_multi_day === true,
    start_time_unknown: blob.start_time_unknown === true,
    ticketing_url:
      typeof blob.ticketing_url === "string" && blob.ticketing_url
        ? blob.ticketing_url
        : null,
    embed_urls: extractEmbedUrls(blob),
  };
}

// ---------------------------------------------------------------------------
// Datetime parsing.
// ---------------------------------------------------------------------------

/** Parse an ISO-8601 string, treating naive strings as UTC. */
function parseIsoDatetime(raw: unknown): Date | null {
  if (typeof raw !== "string" || !raw) return null;
  // JS Date accepts ISO-8601 natively. Naive strings (no offset) are
  // parsed as local time, so we coerce to UTC by appending 'Z' when no
  // offset is present.
  const needsUtc = !/[zZ]$|[+-]\d\d:\d\d$/.test(raw);
  const normalized = needsUtc ? `${raw}Z` : raw;
  const d = new Date(normalized);
  if (Number.isNaN(d.getTime())) return null;
  return d;
}

export function getDefaultTzName(): string {
  return getSettings().locale.defaultTimezone;
}

export function parseEventDatetime(blob: SearchBlob): Date | null {
  return parseIsoDatetime(blob.event_datetime);
}

export function parseEventDatetimes(blob: SearchBlob): Date[] | null {
  const raw = blob.event_datetimes;
  if (!Array.isArray(raw) || raw.length === 0) return null;

  const parsed: Date[] = [];
  for (const item of raw) {
    const d = parseIsoDatetime(item);
    if (d !== null) parsed.push(d);
  }
  if (parsed.length === 0) return null;

  // Dedupe by (year, month, day) in the default zone, keeping the earliest
  // occurrence, so the summary list is stable per local calendar day.
  const tz = getDefaultTzName();
  const seen = new Map<string, Date>();
  for (const dt of parsed) {
    const dateKey = formatDateKeyInZone(dt, tz);
    const existing = seen.get(dateKey);
    if (!existing || dt < existing) seen.set(dateKey, dt);
  }
  const out = Array.from(seen.values()).sort(
    (a, b) => a.getTime() - b.getTime(),
  );
  return out.length > 0 ? out : null;
}

/** The ranges that are runs: long, with known opening days. */
export function parseRuns(blob: SearchBlob): EventDateRange[] {
  const ranges = blob.event_datetime_ranges;
  return Array.isArray(ranges) ? (ranges as EventDateRange[]).filter((range) => range && isRun(range)) : [];
}

/** The next start of an event that has runs, single dates included. */
export function nextRunDate(blob: SearchBlob, now: Date = new Date()): Date | null {
  const runs = parseRuns(blob);
  if (runs.length === 0) return null;
  const today = runDayKey(now);
  const runStarts = new Set(runs.map((run) => Date.parse(run.start)));
  const single = (parseEventDatetimes(blob) ?? []).filter(
    (date) => !runStarts.has(date.getTime()) && runDayKey(date) >= today,
  );
  const next = parseIsoDatetime(nextRunStart(runs, today));
  return [...single, ...(next ? [next] : [])].sort((a, b) => a.getTime() - b.getTime())[0] ?? null;
}

/** Keep only the days of a range whose start time is unknown. */
export function dropRangeTimes(range: EventDateRange): EventDateRange {
  const day = (value: string | null | undefined): string | null => {
    const date = parseIsoDatetime(value);
    return date ? toEventDateString(date, true) : null;
  };
  const start = day(range.start) as string;
  const stop = day(range.stop);
  return { ...range, start, stop: stop === start ? null : stop };
}

/** ISO instant, or the local `YYYY-MM-DD` when the start time is unknown. */
export function toEventDateString(dt: Date, startTimeUnknown: boolean): string {
  return startTimeUnknown
    ? formatDateKeyInZone(dt, getDefaultTzName())
    : dt.toISOString();
}

function formatDateKeyInZone(dt: Date, tz: string): string {
  try {
    const dtf = new Intl.DateTimeFormat("en-CA", {
      timeZone: tz,
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
    });
    return dtf.format(dt);
  } catch {
    return dt.toISOString().slice(0, 10);
  }
}

// ---------------------------------------------------------------------------
// JSON field parsing.
// ---------------------------------------------------------------------------

export function parseJsonField(value: unknown): unknown {
  if (value === null || value === undefined) return null;
  if (typeof value === "object") {
    if (Array.isArray(value)) return value.length === 0 ? null : value;
    const obj = value as Record<string, unknown>;
    const hasTruthy = Object.values(obj).some(
      (v) => v !== null && v !== undefined && v !== "",
    );
    return hasTruthy ? obj : null;
  }
  if (typeof value === "string") {
    if (value === "{}" || value === "null") return null;
    try {
      const parsed = JSON.parse(value) as unknown;
      if (parsed === null || parsed === undefined) return null;
      if (Array.isArray(parsed)) return parsed.length === 0 ? null : parsed;
      if (typeof parsed === "object") {
        const hasTruthy = Object.values(
          parsed as Record<string, unknown>,
        ).some((v) => v !== null && v !== undefined && v !== "");
        return hasTruthy ? parsed : null;
      }
      return parsed;
    } catch {
      return null;
    }
  }
  return null;
}

export function flattenUrlList(value: unknown): string[] | null {
  if (!value) return null;
  if (Array.isArray(value)) {
    const out: string[] = [];
    for (const item of value) {
      if (Array.isArray(item)) {
        for (const inner of item) out.push(String(inner));
      } else {
        out.push(String(item));
      }
    }
    return out.length > 0 ? out : null;
  }
  const parsed = parseJsonField(value);
  if (Array.isArray(parsed)) return parsed.map((u) => String(u));
  return null;
}

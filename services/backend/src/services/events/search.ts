/**
 * Structured event query filtering and listing (no free-text search or embeddings).
 */

import type { Sql } from "postgres";

import {
  FETCH_EVENT_ROWS_QUERY,
  FETCH_PAST_EVENT_ROWS_QUERY,
  runUnsafe,
} from "../../db/queries/events";
import { computeTimeWindow, resolveTimezoneName, type TimeIntent } from "./time-window";

export interface EventRowRaw {
  poster_id: string;
  file_path: string | null;
  enriched_at: Date | string | null;
  search_blob: unknown;
  is_safe: boolean;
  rejection_reason: string | null;
  rejection_details: string | null;
  next_event_datetime: Date | string | null;
  last_event_datetime: Date | string | null;
}

export interface EventQueryFilterSpec {
  city: string | null;
  event_type: string | null;
  venue: string | null;
  tags: string[] | null;
  window_start: Date | null;
  window_end: Date | null;
  weekend_only: boolean;
  weekend_timezone: string | null;
  free_only: boolean;
}

function normalizeFilterValue(value: string | null | undefined): string | null {
  if (!value) return null;
  const v = value.trim().toLowerCase();
  return v || null;
}

function normalizeFilterTags(
  value: string | readonly string[] | null | undefined,
): string[] | null {
  if (value === null || value === undefined) return null;
  const sources = typeof value === "string" ? value.split(",") : [...value];
  const tags = sources
    .map((v) => v.trim().toLowerCase())
    .filter((v): v is string => v.length > 0);
  return tags.length === 0 ? null : tags;
}

function deriveTimeFilters(args: {
  time_intent: TimeIntent | null | undefined;
  timezone: string | null | undefined;
  now?: Date;
}): {
  window_start: Date | null;
  window_end: Date | null;
  weekend_only: boolean;
  weekend_timezone: string | null;
} {
  const { time_intent, timezone, now } = args;
  if (time_intent === "upcoming") {
    return {
      window_start: now ?? new Date(),
      window_end: null,
      weekend_only: false,
      weekend_timezone: null,
    };
  }
  if (time_intent === "weekend") {
    return {
      window_start: now ?? new Date(),
      window_end: null,
      weekend_only: true,
      weekend_timezone: resolveTimezoneName(timezone ?? null),
    };
  }
  if (time_intent) {
    const window = computeTimeWindow(time_intent, {
      timezone: timezone ?? null,
      nowUtc: now,
    });
    return {
      window_start: window.startUtc,
      window_end: window.endUtc,
      weekend_only: false,
      weekend_timezone: null,
    };
  }
  return {
    window_start: null,
    window_end: null,
    weekend_only: false,
    weekend_timezone: null,
  };
}

export function buildEventQueryFilterSpec(args: {
  city?: string | null;
  event_type?: string | null;
  venue?: string | null;
  genre?: string | readonly string[] | null;
  time_intent?: TimeIntent | null;
  timezone?: string | null;
  now?: Date;
  window_start?: Date | null;
  window_end?: Date | null;
  free?: boolean | null;
}): EventQueryFilterSpec {
  const time = deriveTimeFilters({
    time_intent: args.time_intent ?? null,
    timezone: args.timezone ?? null,
    now: args.now,
  });
  const windowStart = time.window_start ?? args.window_start ?? null;
  const windowEnd = time.window_end ?? args.window_end ?? null;
  return {
    city: normalizeFilterValue(args.city ?? null),
    event_type: normalizeFilterValue(args.event_type ?? null),
    venue: normalizeFilterValue(args.venue ?? null),
    tags: normalizeFilterTags(args.genre ?? null),
    window_start: windowStart,
    window_end: windowEnd,
    weekend_only: time.weekend_only,
    weekend_timezone: time.weekend_timezone,
    free_only: args.free === true,
  };
}

export function hasStructuredFilters(spec: EventQueryFilterSpec): boolean {
  return Boolean(
    spec.city ||
      spec.event_type ||
      spec.venue ||
      spec.tags ||
      spec.window_start ||
      spec.window_end ||
      spec.weekend_only ||
      spec.free_only,
  );
}

/** Upcoming + undated list using SQL LIMIT + OFFSET directly. */
export async function listEventRows(args: {
  sql: Sql;
  spec: EventQueryFilterSpec;
  limit: number;
  offset: number;
}): Promise<EventRowRaw[]> {
  return runUnsafe<EventRowRaw>(args.sql, FETCH_EVENT_ROWS_QUERY, [
    args.spec.city,
    args.spec.venue,
    args.spec.event_type,
    args.spec.tags,
    args.spec.window_start,
    args.spec.window_end,
    args.spec.weekend_only,
    args.spec.weekend_timezone,
    args.spec.free_only,
    args.limit,
    args.offset,
  ]);
}

/** Past-only list (most-recent-past first). */
export async function listPastEventRows(args: {
  sql: Sql;
  spec: EventQueryFilterSpec;
  limit: number;
  offset: number;
}): Promise<EventRowRaw[]> {
  return runUnsafe<EventRowRaw>(args.sql, FETCH_PAST_EVENT_ROWS_QUERY, [
    args.spec.city,
    args.spec.venue,
    args.spec.event_type,
    args.spec.tags,
    args.spec.window_start,
    args.spec.window_end,
    args.spec.weekend_only,
    args.spec.weekend_timezone,
    args.spec.free_only,
    args.limit,
    args.offset,
  ]);
}

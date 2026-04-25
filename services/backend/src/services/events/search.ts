/**
 * Search orchestration.
 *
 * Responsibilities:
 *   1. Shape caller inputs into the SQL parameter set (filters,
 *      time-window, timezone).
 *   2. Encode the query text to a pgvector literal (or pass null when
 *      the encoder is unavailable, falling back to BM25-only).
 *   3. Run the RRF hybrid search SQL verbatim.
 */

import type { Sql } from "postgres";

import {
  FETCH_EVENT_ROWS_QUERY,
  FETCH_PAST_EVENT_ROWS_QUERY,
  FETCH_SEARCH_ROWS_QUERY,
  TEXT_SEARCH_CONFIG,
  TRGM_SIMILARITY_LIMIT,
  runUnsafe,
} from "../../db/queries/events";
import { encode, toPgVectorLiteral } from "../../embeddings/encoder";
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
}

function normalizeFilterValue(value: string | null | undefined): string | null {
  if (!value) return null;
  const v = value.trim().toLowerCase();
  return v || null;
}

function normalizeFilterTags(value: string | readonly string[] | null | undefined): string[] | null {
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
}): EventQueryFilterSpec {
  const time = deriveTimeFilters({
    time_intent: args.time_intent ?? null,
    timezone: args.timezone ?? null,
    now: args.now,
  });
  // Explicit `window_start` from the caller (e.g. landing feed's
  // "hide past events" cutoff) wins when no time_intent derived one.
  const windowStart = time.window_start ?? args.window_start ?? null;
  return {
    city: normalizeFilterValue(args.city ?? null),
    event_type: normalizeFilterValue(args.event_type ?? null),
    venue: normalizeFilterValue(args.venue ?? null),
    tags: normalizeFilterTags(args.genre ?? null),
    window_start: windowStart,
    window_end: time.window_end,
    weekend_only: time.weekend_only,
    weekend_timezone: time.weekend_timezone,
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
      spec.weekend_only,
  );
}

async function computeQueryEmbedding(text: string): Promise<string | null> {
  try {
    const vec = await encode(text);
    if (vec === null) return null;
    return toPgVectorLiteral(vec);
  } catch (err) {
    console.warn("[search] embedding encode failed:", err);
    return null;
  }
}

export interface SearchRowsArgs {
  sql: Sql;
  query: string;
  limit: number;
  time_intent?: TimeIntent | null;
  city?: string | null;
  timezone?: string | null;
  now?: Date;
}

export async function searchRows(args: SearchRowsArgs): Promise<EventRowRaw[]> {
  const rawQuery = (args.query ?? "").trim();
  const hasCityFilter = Boolean(args.city && args.city.trim());
  if (!rawQuery && !args.time_intent && !hasCityFilter) return [];

  const spec = buildEventQueryFilterSpec({
    city: args.city ?? null,
    time_intent: args.time_intent ?? null,
    timezone: args.timezone ?? null,
    now: args.now,
  });

  if (rawQuery) {
    const vecLiteral = await computeQueryEmbedding(rawQuery);
    return runSearchInTransaction(args.sql, {
      query: rawQuery,
      limit: args.limit,
      spec,
      vecLiteral,
    });
  }
  if (hasStructuredFilters(spec)) {
    return runUnsafe<EventRowRaw>(args.sql, FETCH_EVENT_ROWS_QUERY, [
      spec.city,
      spec.venue,
      spec.event_type,
      spec.tags,
      spec.window_start,
      spec.window_end,
      spec.weekend_only,
      spec.weekend_timezone,
      args.limit,
      0,
    ]);
  }
  return [];
}

async function runSearchInTransaction(
  sql: Sql,
  args: {
    query: string;
    limit: number;
    spec: EventQueryFilterSpec;
    vecLiteral: string | null;
  },
): Promise<EventRowRaw[]> {
  // pg_trgm threshold must be scoped to the transaction so pooled
  // connections don't bleed the lowered limit across requests.
  const result = await sql.begin(async (tx) => {
    await tx.unsafe(`SELECT set_config('pg_trgm.similarity_threshold', $1, TRUE)`, [
      String(TRGM_SIMILARITY_LIMIT),
    ]);
    return tx.unsafe(FETCH_SEARCH_ROWS_QUERY, [
      TEXT_SEARCH_CONFIG,
      args.query,
      args.limit,
      args.spec.city,
      args.spec.venue,
      args.spec.event_type,
      args.spec.tags,
      args.spec.window_start,
      args.spec.window_end,
      args.spec.weekend_only,
      args.spec.weekend_timezone,
      args.vecLiteral,
    ]);
  });
  return result as unknown as EventRowRaw[];
}

/** Upcoming + undated list. Cursor-aware wrapper around
 *  `FETCH_EVENT_ROWS_QUERY`. */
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
    args.limit,
    args.offset,
  ]);
}

/** Past-only list. Mirrors `listEventRows` but uses the inverse date
 *  predicate and orders most-recent-past first. */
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
    args.limit,
    args.offset,
  ]);
}

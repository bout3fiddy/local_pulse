/**
 * Event read-service — the stable surface WP-11 (MCP) and WP-12 (CLI)
 * import, layered on the TS search + detail modules.
 *
 * Three entry points cover the full read surface:
 *   - `searchEvents`     — list + search (hybrid RRF + time / city filters).
 *   - `getEventSummary`  — compact card for MCP + CLI.
 *   - `getEventDetail`   — full detail with optional owner-visible fields.
 *
 * Every caller downstream (MCP tool handlers, CLI) should import the
 * public interface from this file, NOT the underlying primitives — that
 * way a future SQL/encoder swap only changes one seam.
 */

import {
  BATCH_MAX_POSTER_IDS,
  createSlug,
  type CityCount,
  type EventDetail,
  type EventSummary,
} from "@localpulse/api-contracts";
import type { Sql } from "postgres";

import {
  FETCH_BY_POSTER_PREFIX_QUERY,
  FETCH_CITY_COUNTS_QUERY,
  FETCH_ENTITIES_FOR_POSTER_QUERY,
  FETCH_ENTITIES_FOR_POSTERS_QUERY,
  FETCH_OWNER_POSTER_ROW_QUERY,
  FETCH_POSTER_ROW_QUERY,
  FETCH_POSTER_ROWS_BATCH_QUERY,
  FETCH_SLUG_CANDIDATES_QUERY,
  runUnsafe,
} from "../../db/queries/events";
import {
  fetchMediaForPoster,
  fetchMediaForPosters,
} from "../../db/queries/poster-media";
import {
  EVENT_SLUG_LOOKUP_LIMIT,
} from "../../db/queries/events-constants";
import { getSettings } from "../../config/env";
import {
  buildEventDetail,
  buildMockEventDetail,
  type EntityRow,
  type EventDetailRow,
} from "./detail";
import {
  parseEventSlug,
  rowMatchesSlug,
  type EventSlugParts,
} from "./event-slug-matcher";
import {
  groupMediaByPoster,
  buildPosterUrl,
  type PosterMediaOut,
} from "./poster-url";
import { buildPricingSummary } from "./pricing";
import {
  extractSearchBlobFields,
  parseEventDatetime,
  parseEventDatetimes,
  parseJsonField,
  type SearchBlob,
} from "./search-blob";
import {
  buildEventQueryFilterSpec,
  listEventRows,
  listPastEventRows,
  searchRows,
  type EventRowRaw,
} from "./search";
import { buildEventSummary } from "./summary";
import type { TimeIntent } from "./time-window";
import { isUuid } from "../../shared/uuid";

// ---------------------------------------------------------------------------
// Public interface
// ---------------------------------------------------------------------------

export interface SearchEventsArgs {
  sql: Sql;
  query?: string;
  limit: number;
  time_intent?: TimeIntent | null;
  city?: string | null;
  event_type?: string | null;
  venue?: string | null;
  genre?: string | readonly string[] | null;
  timezone?: string | null;
  offset?: number;
  now?: Date;
  window_start?: Date | null;
}

/** Search + list rolled into one call. When `query` is empty, behaves like
 *  the landing feed (time/city/venue filters apply). */
export async function searchEvents(
  args: SearchEventsArgs,
): Promise<EventSummary[]> {
  const sql = args.sql;
  const trimmedQuery = (args.query ?? "").trim();
  const hasFilters = Boolean(
    args.time_intent ||
      args.city ||
      args.event_type ||
      args.venue ||
      args.genre ||
      args.window_start,
  );

  let rows: EventRowRaw[];
  if (trimmedQuery || hasFilters) {
    if (trimmedQuery) {
      rows = await searchRows({
        sql,
        query: trimmedQuery,
        limit: args.limit,
        time_intent: args.time_intent ?? null,
        city: args.city ?? null,
        timezone: args.timezone ?? null,
        now: args.now,
      });
    } else {
      const spec = buildEventQueryFilterSpec({
        city: args.city ?? null,
        event_type: args.event_type ?? null,
        venue: args.venue ?? null,
        genre: args.genre ?? null,
        time_intent: args.time_intent ?? null,
        timezone: args.timezone ?? null,
        now: args.now,
        window_start: args.window_start ?? null,
      });
      rows = await listEventRows({
        sql,
        spec,
        limit: args.limit,
        offset: args.offset ?? 0,
      });
    }
  } else {
    // Pure list — no filters, no search term.
    const spec = buildEventQueryFilterSpec({
      city: null,
      event_type: null,
      venue: null,
      genre: null,
    });
    rows = await listEventRows({
      sql,
      spec,
      limit: args.limit,
      offset: args.offset ?? 0,
    });
  }

  return rowsToSummaries(sql, rows);
}

/** Past-only feed for the landing's Past tab. Same filter surface as
 *  `searchEvents` (city / venue / event_type / genre) but the SQL
 *  uses `EVENT_PAST_PREDICATE_SQL` and orders most-recent-past first. */
export interface SearchPastEventsArgs {
  sql: Sql;
  limit: number;
  city?: string | null;
  event_type?: string | null;
  venue?: string | null;
  genre?: string | readonly string[] | null;
  offset?: number;
}

export async function searchPastEvents(
  args: SearchPastEventsArgs,
): Promise<EventSummary[]> {
  const { sql } = args;
  const spec = buildEventQueryFilterSpec({
    city: args.city ?? null,
    event_type: args.event_type ?? null,
    venue: args.venue ?? null,
    genre: args.genre ?? null,
  });
  const rows = await listPastEventRows({
    sql,
    spec,
    limit: args.limit,
    offset: args.offset ?? 0,
  });
  return rowsToSummaries(sql, rows);
}

async function rowsToSummaries(
  sql: Sql,
  rows: EventRowRaw[],
): Promise<EventSummary[]> {
  if (rows.length === 0) return [];
  const posterIds = rows.map((r) => String(r.poster_id));
  const mediaRows = await fetchMediaForPosters(
    sql,
    posterIds,
    getSettings().media.maxPosterMediaFiles,
  );
  const mediaByPoster = groupMediaByPoster(mediaRows);
  const summaries: EventSummary[] = [];
  for (const row of rows) {
    const summary = buildSummaryFromRow(row, { mediaByPoster });
    if (summary) summaries.push(summary);
  }
  return summaries;
}

/** Fetch event detail by poster_id. Optional `ownerEmail` unlocks
 *  owner-visible rows (status = enriched, unpublished drafts, etc.). */
export async function getEventDetail(args: {
  sql: Sql;
  poster_id: string;
  owner_email?: string | null;
  include_private?: boolean;
  visual_test_mode?: boolean;
}): Promise<EventDetail | null> {
  if (args.visual_test_mode) return buildMockEventDetail(args.poster_id);
  // Non-UUID input is a 404, not a 500. Without this guard the DB cast
  // fails and postgres.js surfaces an unhandled 500 —
  // short-circuit cleanly.
  if (!isUuid(args.poster_id)) return null;

  const { sql } = args;
  const rows = await runUnsafe<EventDetailRow>(sql, FETCH_POSTER_ROW_QUERY, [
    args.poster_id,
  ]);
  let row: EventDetailRow | undefined = rows[0];
  if (!row && args.owner_email) {
    const ownerRows = await runUnsafe<EventDetailRow>(
      sql,
      FETCH_OWNER_POSTER_ROW_QUERY,
      [args.poster_id, args.owner_email],
    );
    row = ownerRows[0];
  }
  if (!row) return null;

  const maxMedia = getSettings().media.maxPosterMediaFiles;
  const [mediaRows, entityRows] = await Promise.all([
    fetchMediaForPoster(sql, args.poster_id, maxMedia),
    runUnsafe<EntityRow>(sql, FETCH_ENTITIES_FOR_POSTER_QUERY, [
      args.poster_id,
    ]),
  ]);
  const posterMedia = groupMediaByPoster(mediaRows).get(String(args.poster_id)) ?? [];

  const posterUrl = buildPosterUrl(row.file_path);
  return buildEventDetail({
    row,
    posterUrl,
    posterMedia,
    entityRows,
    includePrivate: args.include_private ?? false,
  });
}

/** Batch detail fetch — at most `BATCH_MAX_POSTER_IDS` (100) per call,
 *  published-only rows (no owner path). Route-layer validation already
 *  enforces the cap; the `.slice` here is a defence-in-depth guard so
 *  non-route callers (MCP, tests) can't accidentally push an unbounded
 *  list through the indexed `= ANY($1::uuid[])` lookup. */
export async function getEventsBatch(args: {
  sql: Sql;
  poster_ids: readonly string[];
  visual_test_mode?: boolean;
}): Promise<Record<string, EventDetail>> {
  if (args.poster_ids.length === 0) return {};
  // Drop non-UUID strings so Postgres' `= ANY($1::uuid[])` cast doesn't
  // crash on garbage input — missing ids fall out silently.
  const ids = args.poster_ids.filter(isUuid).slice(0, BATCH_MAX_POSTER_IDS);
  if (ids.length === 0) return {};

  if (args.visual_test_mode) {
    const out: Record<string, EventDetail> = {};
    for (const pid of ids) out[pid] = buildMockEventDetail(pid);
    return out;
  }

  const { sql } = args;
  const rows = await runUnsafe<EventDetailRow>(
    sql,
    FETCH_POSTER_ROWS_BATCH_QUERY,
    [ids as unknown as string[], ids.length],
  );
  if (rows.length === 0) return {};

  const foundIds = rows.map((r) => String(r.poster_id));
  const [mediaRows, entitiesMap] = await Promise.all([
    fetchMediaForPosters(sql, foundIds, getSettings().media.maxPosterMediaFiles),
    fetchEntitiesForPosters(sql, foundIds),
  ]);
  const mediaByPoster = groupMediaByPoster(mediaRows);

  const result: Record<string, EventDetail> = {};
  for (const row of rows) {
    const pid = String(row.poster_id);
    const detail = buildEventDetail({
      row,
      posterUrl: buildPosterUrl(row.file_path),
      posterMedia: mediaByPoster.get(pid) ?? [],
      entityRows: entitiesMap.get(pid) ?? [],
      includePrivate: false,
    });
    if (detail) result[pid] = detail;
  }
  return result;
}

/** Slug-based detail lookup. */
export async function getEventBySlug(args: {
  sql: Sql;
  city_slug: string | null;
  event_slug: string;
  owner_email?: string | null;
}): Promise<EventDetail | null> {
  const { sql } = args;
  const parsed = parseEventSlug(args.event_slug);
  const citySlugNormalized = (args.city_slug ?? "").trim().toLowerCase();

  if (parsed.poster_suffix) {
    const rows = await runUnsafe<{
      poster_id: string;
      search_blob: unknown;
    }>(sql, FETCH_BY_POSTER_PREFIX_QUERY, [parsed.poster_suffix]);
    const row = rows[0];
    if (row && rowMatchesSlug(row, "", parsed as EventSlugParts)) {
      return getEventDetail({
        sql,
        poster_id: String(row.poster_id),
        owner_email: args.owner_email ?? null,
      });
    }
  }

  const titleHint = parsed.base_slug
    ? `%${parsed.base_slug.replace(/-/g, " ")}%`
    : null;
  const cityHint = citySlugNormalized
    ? `%${citySlugNormalized.replace(/-/g, " ")}%`
    : null;

  const candidates = await runUnsafe<{
    poster_id: string;
    search_blob: unknown;
  }>(sql, FETCH_SLUG_CANDIDATES_QUERY, [
    titleHint,
    cityHint,
    EVENT_SLUG_LOOKUP_LIMIT,
  ]);
  for (const row of candidates) {
    if (rowMatchesSlug(row, citySlugNormalized, parsed)) {
      return getEventDetail({
        sql,
        poster_id: String(row.poster_id),
        owner_email: args.owner_email ?? null,
      });
    }
  }
  return null;
}

export interface CityCountRow {
  slug_key: string | null;
  display_city: string | null;
  count: bigint | number | string;
}

/** Pure row → CityCount projection. Split out so tests can pin
 *  label/slug/count normalisation without a live DB.
 *
 *  Slugs go through `createSlug` (not `createCitySlug`) so the chip's
 *  slug key matches what `filterEventsByCitySlug` applies to each
 *  event's `venue_city` on the client. Using `createCitySlug` here
 *  would strip postal prefixes / short country tokens server-side
 *  while the client filter keeps them, so a chip labelled "Utrecht"
 *  (slug `utrecht`) would filter to zero if its underlying events
 *  had `venue_city = "3511 BD Utrecht"` (client slug
 *  `3511-bd-utrecht`). Two SQL rows that happen to collapse to the
 *  same frontend slug get merged (count summed, highest-count label
 *  wins) so the response has unique slugs and the chip row stays
 *  sorted by count. */
export function mapCityCountRows(rows: readonly CityCountRow[]): CityCount[] {
  // `topCount` is the highest *individual* row count seen for this
  // slug — comparing new rows against `count` (the running total)
  // would silently depend on SQL ordering, since an inflated total
  // always beats any single later row.
  const bySlug = new Map<
    string,
    { city: string; count: number; topCount: number }
  >();
  for (const row of rows) {
    const display = (row.display_city ?? "").trim();
    if (!display) continue;
    const slug = createSlug(display);
    if (!slug) continue;
    const count = Number(row.count);
    if (!Number.isFinite(count) || count <= 0) continue;
    const existing = bySlug.get(slug);
    if (!existing) {
      bySlug.set(slug, { city: display, count, topCount: count });
      continue;
    }
    if (count > existing.topCount) {
      existing.city = display;
      existing.topCount = count;
    }
    existing.count += count;
  }
  return [...bySlug.entries()]
    .map(([slug, v]) => ({ city: v.city, slug, count: v.count }))
    .sort((a, b) => b.count - a.count || a.city.localeCompare(b.city));
}

export async function getCityCounts(args: {
  sql: Sql;
}): Promise<CityCount[]> {
  const rows = await runUnsafe<CityCountRow>(
    args.sql,
    FETCH_CITY_COUNTS_QUERY,
    [],
  );
  return mapCityCountRows(rows);
}

/** Compact summary accessor used by CLI + MCP card lists. */
export async function getEventSummary(args: {
  sql: Sql;
  poster_id: string;
}): Promise<EventSummary | null> {
  const { sql } = args;
  const rows = await runUnsafe<EventDetailRow>(sql, FETCH_POSTER_ROW_QUERY, [
    args.poster_id,
  ]);
  const row = rows[0];
  if (!row) return null;
  // Project detail-row into an `EventRowRaw`-shaped object so we can
  // reuse buildSummaryFromRow directly.
  const pseudoRow: EventRowRaw = {
    poster_id: String(row.poster_id),
    file_path: row.file_path,
    enriched_at: row.enriched_at,
    search_blob: row.search_blob,
    is_safe: true,
    rejection_reason: null,
    rejection_details: null,
    next_event_datetime: null,
    last_event_datetime: null,
  };
  const media = await fetchMediaForPoster(
    sql,
    args.poster_id,
    getSettings().media.maxPosterMediaFiles,
  );
  const mediaByPoster = groupMediaByPoster(media);
  return buildSummaryFromRow(pseudoRow, { mediaByPoster });
}

// ---------------------------------------------------------------------------
// Row → summary helper (shared between list + search paths)
// ---------------------------------------------------------------------------

function buildSummaryFromRow(
  row: EventRowRaw,
  opts: { mediaByPoster: Map<string, PosterMediaOut[]> },
): EventSummary | null {
  const parsed = parseJsonField(row.search_blob);
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
    return null;
  }
  const blob = parsed as SearchBlob;
  const fields = extractSearchBlobFields(blob);
  if (!fields.title) return null;

  const posterUrl = buildPosterUrl(row.file_path);
  const eventDatetime = parseEventDatetime(blob);
  const eventDatetimes = parseEventDatetimes(blob);
  const rawPricing = blob.pricing;
  const pricingSummary = buildPricingSummary(rawPricing);

  const isSafe = row.is_safe ?? true;
  const isRejected = isSafe === null ? false : !isSafe;

  const posterId = String(row.poster_id);
  return buildEventSummary({
    poster_id: posterId,
    poster_url: posterUrl,
    poster_media: opts.mediaByPoster.get(posterId) ?? [],
    fields,
    event_datetime: eventDatetime,
    event_datetimes: eventDatetimes,
    pricing: pricingSummary,
    is_rejected: isRejected,
    rejection_reason: row.rejection_reason ?? null,
    rejection_details: row.rejection_details ?? null,
  });
}

async function fetchEntitiesForPosters(
  sql: Sql,
  posterIds: readonly string[],
): Promise<Map<string, EntityRow[]>> {
  if (posterIds.length === 0) return new Map();
  const rows = await runUnsafe<EntityRow & { poster_id: string }>(
    sql,
    FETCH_ENTITIES_FOR_POSTERS_QUERY,
    [posterIds as unknown as string[]],
  );
  const out = new Map<string, EntityRow[]>();
  for (const row of rows) {
    const key = String(row.poster_id);
    const bucket = out.get(key) ?? [];
    bucket.push({
      entity_id: row.entity_id,
      name: row.name,
      entity_type: row.entity_type,
      description: row.description ?? null,
      event_role: row.event_role ?? null,
      links: row.links,
    });
    out.set(key, bucket);
  }
  return out;
}

// Re-export the most-used types so downstream callers import from one spot.
export type { EventRowRaw, EventSummary, EventDetail };

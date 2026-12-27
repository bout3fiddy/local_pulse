/**
 * Read-only event & catalog read-service — shared by REST, catalog feeds, and MCP.
 */

import {
  BATCH_MAX_POSTER_IDS,
  createSlug,
  type CatalogCity,
  type CatalogResponse,
  type CityCatalogFeed,
  type CityCount,
  type EventDetail,
  type EventSummary,
} from "@localpulse/api-contracts";
import type { Sql } from "postgres";

import {
  FETCH_BY_POSTER_PREFIX_QUERY,
  FETCH_CATALOG_CITIES_QUERY,
  FETCH_CITY_COUNTS_QUERY,
  FETCH_CITY_FEED_EVENTS_QUERY,
  FETCH_ENTITIES_FOR_POSTER_QUERY,
  FETCH_ENTITIES_FOR_POSTERS_QUERY,
  FETCH_POSTER_ROW_QUERY,
  FETCH_POSTER_ROWS_BATCH_QUERY,
  FETCH_SLUG_CANDIDATES_QUERY,
  runUnsafe,
} from "../../db/queries/events";
import {
  fetchMediaForPoster,
  fetchMediaForPosters,
} from "../../db/queries/poster-media";
import { EVENT_SLUG_LOOKUP_LIMIT } from "../../db/queries/events-constants";
import { getSettings } from "../../config/env";
import { toAbsoluteUrl } from "../seo/url";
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
  type EventRowRaw,
} from "./search";
import { buildEventSummary } from "./summary";
import type { TimeIntent } from "./time-window";
import { isUuid } from "../../shared/uuid";

// ---------------------------------------------------------------------------
// Structured event listing (no free-text search)
// ---------------------------------------------------------------------------

export interface ListEventsArgs {
  sql: Sql;
  limit: number;
  offset?: number;
  time_intent?: TimeIntent | null;
  city?: string | null;
  event_type?: string | null;
  venue?: string | null;
  genre?: string | readonly string[] | null;
  timezone?: string | null;
  now?: Date;
  window_start?: Date | null;
  window_end?: Date | null;
  free?: boolean | null;
}

export async function listEvents(args: ListEventsArgs): Promise<EventSummary[]> {
  const spec = buildEventQueryFilterSpec({
    city: args.city ?? null,
    event_type: args.event_type ?? null,
    venue: args.venue ?? null,
    genre: args.genre ?? null,
    time_intent: args.time_intent ?? null,
    timezone: args.timezone ?? null,
    now: args.now,
    window_start: args.window_start ?? null,
    window_end: args.window_end ?? null,
    free: args.free ?? null,
  });
  const rows = await listEventRows({
    sql: args.sql,
    spec,
    limit: args.limit,
    offset: args.offset ?? 0,
  });
  return rowsToSummaries(args.sql, rows);
}

export interface ListPastEventsArgs {
  sql: Sql;
  limit: number;
  offset?: number;
  city?: string | null;
  event_type?: string | null;
  venue?: string | null;
  genre?: string | readonly string[] | null;
  free?: boolean | null;
}

export async function listPastEvents(
  args: ListPastEventsArgs,
): Promise<EventSummary[]> {
  const spec = buildEventQueryFilterSpec({
    city: args.city ?? null,
    event_type: args.event_type ?? null,
    venue: args.venue ?? null,
    genre: args.genre ?? null,
    free: args.free ?? null,
  });
  const rows = await listPastEventRows({
    sql: args.sql,
    spec,
    limit: args.limit,
    offset: args.offset ?? 0,
  });
  return rowsToSummaries(args.sql, rows);
}

async function rowsToSummaries(
  sql: Sql,
  rows: EventRowRaw[],
  opts: { withMedia: boolean } = { withMedia: true },
): Promise<EventSummary[]> {
  if (rows.length === 0) return [];
  const mediaRows = opts.withMedia
    ? await fetchMediaForPosters(
        sql,
        rows.map((r) => String(r.poster_id)),
        getSettings().media.maxPosterMediaFiles,
      )
    : [];
  const mediaByPoster = groupMediaByPoster(mediaRows);
  const summaries: EventSummary[] = [];
  for (const row of rows) {
    const summary = buildSummaryFromRow(row, { mediaByPoster });
    if (summary) summaries.push(summary);
  }
  return summaries;
}

// ---------------------------------------------------------------------------
// Event detail & batch (published-only)
// ---------------------------------------------------------------------------

export async function getEventDetail(args: {
  sql: Sql;
  poster_id: string;
  visual_test_mode?: boolean;
}): Promise<EventDetail | null> {
  if (args.visual_test_mode) return buildMockEventDetail(args.poster_id);
  if (!isUuid(args.poster_id)) return null;

  const { sql } = args;
  const rows = await runUnsafe<EventDetailRow>(sql, FETCH_POSTER_ROW_QUERY, [
    args.poster_id,
  ]);
  const row = rows[0];
  if (!row) return null;

  const maxMedia = getSettings().media.maxPosterMediaFiles;
  const [mediaRows, entityRows] = await Promise.all([
    fetchMediaForPoster(sql, args.poster_id, maxMedia),
    runUnsafe<EntityRow>(sql, FETCH_ENTITIES_FOR_POSTER_QUERY, [
      args.poster_id,
    ]),
  ]);
  const posterMedia =
    groupMediaByPoster(mediaRows).get(String(args.poster_id)) ?? [];

  const posterUrl = buildPosterUrl(row.file_path);
  return buildEventDetail({
    row,
    posterUrl,
    posterMedia,
    entityRows,
    includePrivate: false,
  });
}

export async function getEventsBatch(args: {
  sql: Sql;
  poster_ids: readonly string[];
  visual_test_mode?: boolean;
}): Promise<Record<string, EventDetail>> {
  if (args.poster_ids.length === 0) return {};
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

export async function getEventBySlug(args: {
  sql: Sql;
  city_slug: string | null;
  event_slug: string;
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
      });
    }
  }
  return null;
}

// ---------------------------------------------------------------------------
// City counts & Catalog rollups
// ---------------------------------------------------------------------------

export interface CityCountRow {
  slug_key: string | null;
  display_city: string | null;
  count: bigint | number | string;
}

export function mapCityCountRows(rows: readonly CityCountRow[]): CityCount[] {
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

export interface CatalogCityRow {
  slug_key: string | null;
  display_city: string | null;
  venue_count: bigint | number | string;
  today_count: bigint | number | string;
  tomorrow_count: bigint | number | string;
  next_week_count: bigint | number | string;
  upcoming_count: bigint | number | string;
}

const KNOWN_NON_NL_CITY_COUNTRIES: Readonly<Record<string, string>> = {
  antwerp: "Belgium",
  antwerpen: "Belgium",
  brussels: "Belgium",
  brussel: "Belgium",
  ghent: "Belgium",
  gent: "Belgium",
  berlin: "Germany",
  cologne: "Germany",
  koln: "Germany",
  hamburg: "Germany",
  munich: "Germany",
  london: "United Kingdom",
  madrid: "Spain",
  paris: "France",
};

export function inferCityCountry(citySlug: string): string {
  return KNOWN_NON_NL_CITY_COUNTRIES[citySlug] ?? "Netherlands";
}

interface MergedCatalogCity extends CatalogCity {
  readonly rawKeys: string[];
}

export function mapCatalogCityRows(
  rows: readonly CatalogCityRow[],
): MergedCatalogCity[] {
  const bySlug = new Map<
    string,
    {
      city: string;
      topCount: number;
      venue_count: number;
      today_count: number;
      tomorrow_count: number;
      next_week_count: number;
      upcoming_count: number;
      rawKeys: string[];
    }
  >();

  for (const row of rows) {
    const display = (row.display_city ?? "").trim();
    const rawKey = (row.slug_key ?? display).trim().toLowerCase();
    if (!display || !rawKey) continue;
    const slug = createSlug(display);
    if (!slug) continue;
    const upcoming = Number(row.upcoming_count);
    if (!Number.isFinite(upcoming) || upcoming <= 0) continue;

    const venues = Math.max(0, Number(row.venue_count) || 0);
    const today = Math.max(0, Number(row.today_count) || 0);
    const tomorrow = Math.max(0, Number(row.tomorrow_count) || 0);
    const nextWeek = Math.max(0, Number(row.next_week_count) || 0);

    const existing = bySlug.get(slug);
    if (!existing) {
      bySlug.set(slug, {
        city: display,
        topCount: upcoming,
        venue_count: venues,
        today_count: today,
        tomorrow_count: tomorrow,
        next_week_count: nextWeek,
        upcoming_count: upcoming,
        rawKeys: [rawKey],
      });
      continue;
    }
    if (upcoming > existing.topCount) {
      existing.city = display;
      existing.topCount = upcoming;
    }
    existing.venue_count += venues;
    existing.today_count += today;
    existing.tomorrow_count += tomorrow;
    existing.next_week_count += nextWeek;
    existing.upcoming_count += upcoming;
    if (!existing.rawKeys.includes(rawKey)) existing.rawKeys.push(rawKey);
  }

  return [...bySlug.entries()]
    .map(([slug, v]) => ({
      city: v.city,
      slug,
      country: inferCityCountry(slug),
      venue_count: v.venue_count,
      today_count: v.today_count,
      tomorrow_count: v.tomorrow_count,
      next_week_count: v.next_week_count,
      upcoming_count: v.upcoming_count,
      json_url: `/${slug}.json`,
      ics_url: `/${slug}.ics`,
      rawKeys: v.rawKeys,
    }))
    .sort((a, b) => b.upcoming_count - a.upcoming_count || a.city.localeCompare(b.city));
}

export async function getCatalog(args: {
  sql: Sql;
  siteUrl?: string;
}): Promise<CatalogResponse> {
  const rows = await runUnsafe<CatalogCityRow>(
    args.sql,
    FETCH_CATALOG_CITIES_QUERY,
    [],
  );
  const merged = mapCatalogCityRows(rows);
  const cities: CatalogCity[] = merged.map(({ rawKeys: _raw, ...c }) => c);
  const totalEvents = cities.reduce((sum, c) => sum + c.upcoming_count, 0);
  const siteUrl = args.siteUrl ?? getSettings().services.siteUrl;
  return {
    total_events: totalEvents,
    total_cities: cities.length,
    mcp_url: toAbsoluteUrl("/mcp", siteUrl),
    cities,
  };
}

export async function getCityCatalogFeed(args: {
  sql: Sql;
  citySlug: string;
  /** Skip the poster-media lookup when the response does not carry it. */
  withMedia?: boolean;
}): Promise<CityCatalogFeed | null> {
  const normalizedSlug = createSlug(args.citySlug);
  if (!normalizedSlug) return null;

  const catalogRows = await runUnsafe<CatalogCityRow>(
    args.sql,
    FETCH_CATALOG_CITIES_QUERY,
    [],
  );
  const merged = mapCatalogCityRows(catalogRows);
  const match = merged.find((c) => c.slug === normalizedSlug);
  if (!match) return null;

  const eventRows = await runUnsafe<EventRowRaw>(
    args.sql,
    FETCH_CITY_FEED_EVENTS_QUERY,
    [match.rawKeys as unknown as string[]],
  );
  const events = await rowsToSummaries(args.sql, eventRows, {
    withMedia: args.withMedia ?? true,
  });
  if (events.length === 0) return null;

  return {
    city: match.city,
    slug: match.slug,
    country: match.country,
    venue_count: match.venue_count,
    total_upcoming: events.length,
    json_url: match.json_url,
    ics_url: match.ics_url,
    events,
  };
}

// ---------------------------------------------------------------------------
// Row → summary helper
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
  const pricingSummary = buildPricingSummary(blob.pricing);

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

export type { EventRowRaw, EventSummary, EventDetail };

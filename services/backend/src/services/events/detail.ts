/**
 * Event-detail serializer.
 *
 * Produces the JSON shape emitted by `/api/events/{poster_id}`. Fallback
 * rules:
 *   1. `_normalize_search_blob` returns `{}` on bad rows.
 *   2. `html.unescape` is applied to title / description / performers.
 *   3. Pricing source precedence: structured `events.pricing` → search-
 *      blob `pricing`/`price`.
 *   4. Tags source precedence: search_blob tags → events.tags.
 *   5. `event_datetime_ranges` preserved verbatim from the events row.
 */

import type { EventDetail, Entity } from "@localpulse/api-contracts";

import { parseIsoToDate } from "../../shared/time-utils";
import { htmlUnescape } from "./html-unescape";
import { normalizeSearchBlobPricing } from "./payload-normalizer";
import { buildPosterUrl, type PosterMediaOut } from "./poster-url";
import { parseRawPricing } from "./pricing";
import {
  extractParticipants,
  extractTags,
  flattenUrlList,
  parseEventDatetime,
  parseEventDatetimes,
  toEventDateString,
  parseJsonField,
  type SearchBlob,
} from "./search-blob";

export interface EventDetailRow {
  poster_id: string;
  file_path: string | null;
  status: string;
  user_provided_urls: unknown;
  ticketing_url: string | null;
  enriched_at: Date | string | null;
  uploaded_by: string | null;
  search_blob: unknown;
  event_description: string | null;
  description_paragraphs: string[] | null;
  tags: string[] | null;
  lineup_text: string | null;
  event_embed_urls: unknown;
  event_pricing: unknown;
  event_datetime_ranges: unknown;
}

export interface EntityRow {
  entity_id: number;
  name: string;
  entity_type: string;
  description: string | null;
  event_role: string | null;
  links: unknown;
}

export interface BuildDetailInput {
  row: EventDetailRow;
  posterUrl: string;
  posterMedia: readonly PosterMediaOut[];
  entityRows: readonly EntityRow[];
  /** When true, the `uploaded_by` field is surfaced on the poster payload. */
  includePrivate?: boolean;
}

function normalizeSearchBlob(row: EventDetailRow): SearchBlob {
  const parsed = parseJsonField(row.search_blob);
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
    return {};
  }
  return parsed as SearchBlob;
}

function toIsoOrNull(value: Date | string | null | undefined): string | null {
  if (value === null || value === undefined) return null;
  if (value instanceof Date) return value.toISOString();
  // Strings already ISO from asyncpg/postgres.js — normalize if missing zone.
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  return d.toISOString();
}

function unescapeOrNull(value: unknown): string | null {
  if (typeof value !== "string" || !value) return null;
  return htmlUnescape(value);
}

function unescapeListOrNull(
  values: readonly string[] | null | undefined,
): string[] | null {
  if (!values || values.length === 0) return values === null ? null : null;
  return values.map((v) => htmlUnescape(v));
}

function buildEntity(row: EntityRow): Entity {
  const linksParsed = parseJsonField(row.links);
  const links =
    Array.isArray(linksParsed) && linksParsed.length > 0
      ? (linksParsed as { type: string; url: string }[])
      : null;
  return {
    entity_id: row.entity_id,
    name: row.name,
    entity_type: row.entity_type,
    description: row.description ?? null,
    event_role: row.event_role ?? null,
    links,
  };
}

/** Keep only the days of a stored range whose start time is unknown. */
function dropRangeTimes(range: unknown): unknown {
  const { start, stop } = (range ?? {}) as { start?: unknown; stop?: unknown };
  const day = (value: unknown): string | null => {
    const date = parseIsoToDate(typeof value === "string" ? value : null);
    return date ? toEventDateString(date, true) : null;
  };
  const startDay = day(start);
  const stopDay = day(stop);
  return { start: startDay, stop: stopDay === startDay ? null : stopDay };
}

export function buildEventDetail(input: BuildDetailInput): EventDetail | null {
  const { row, posterUrl, posterMedia, entityRows, includePrivate } = input;
  const posterId = String(row.poster_id);

  const searchBlob = normalizeSearchBlob(row);

  // --- Poster payload ---------------------------------------------------
  const userProvidedUrls = flattenUrlList(row.user_provided_urls);
  let tags: string[] | null = row.tags ?? null;
  const blobTags = extractTags(searchBlob);
  if (blobTags.length > 0) tags = blobTags;

  let ticketingUrl: string | null = row.ticketing_url ?? null;
  if (!ticketingUrl && typeof searchBlob.ticketing_url === "string") {
    ticketingUrl = searchBlob.ticketing_url;
  }

  const posterPayload: EventDetail["poster"] = {
    poster_id: posterId,
    file_path: row.file_path ?? null,
    status: row.status,
    tags: tags ?? null,
    user_provided_urls: userProvidedUrls ?? null,
    ticketing_url: ticketingUrl,
    enriched_at: toIsoOrNull(row.enriched_at),
  };
  if (includePrivate) {
    (posterPayload as Record<string, unknown>).uploaded_by =
      row.uploaded_by ?? null;
  }

  // --- Event payload ----------------------------------------------------
  const eventDatetime = parseEventDatetime(searchBlob);
  const eventDatetimes = parseEventDatetimes(searchBlob);
  const startTimeUnknown = searchBlob.start_time_unknown === true;

  let pricingValue: Record<string, unknown> | null = null;
  const rawBlobPricing = normalizeSearchBlobPricing(searchBlob);
  if (rawBlobPricing !== null && rawBlobPricing !== undefined) {
    const parsed = parseRawPricing(rawBlobPricing);
    if (Object.keys(parsed).length > 0) pricingValue = parsed;
  }
  if (
    row.event_pricing !== null &&
    typeof row.event_pricing === "object" &&
    !Array.isArray(row.event_pricing)
  ) {
    pricingValue = row.event_pricing as Record<string, unknown>;
  }

  const rawTitle =
    typeof searchBlob.title === "string" && searchBlob.title
      ? searchBlob.title
      : "Event";
  const title = htmlUnescape(String(rawTitle));

  const descriptionSource =
    row.event_description ??
    (typeof searchBlob.description === "string"
      ? searchBlob.description
      : null);

  let embedUrls: unknown = null;
  if (row.event_embed_urls !== null && row.event_embed_urls !== undefined) {
    const parsed = parseJsonField(row.event_embed_urls);
    if (Array.isArray(parsed)) embedUrls = parsed;
  }

  let eventDatetimeRanges: unknown = null;
  if (
    row.event_datetime_ranges !== null &&
    row.event_datetime_ranges !== undefined
  ) {
    const parsed = parseJsonField(row.event_datetime_ranges);
    if (Array.isArray(parsed)) {
      eventDatetimeRanges = startTimeUnknown ? parsed.map(dropRangeTimes) : parsed;
    }
  }

  const eventPayload: EventDetail["event"] = {
    event_id: posterId,
    title,
    description: unescapeOrNull(descriptionSource),
    schedule: null,
    event_datetime: eventDatetime
      ? toEventDateString(eventDatetime, startTimeUnknown)
      : null,
    event_datetimes:
      eventDatetimes && eventDatetimes.length > 0
        ? eventDatetimes.map((d) => toEventDateString(d, startTimeUnknown))
        : null,
    event_datetime_ranges: (eventDatetimeRanges ?? null) as
      | EventDetail["event"]["event_datetime_ranges"],
    performers: unescapeListOrNull(extractParticipants(searchBlob)),
    pricing: pricingValue,
    event_page_url: null,
    is_recurring: searchBlob.is_recurring === true,
    recurrence_pattern:
      typeof searchBlob.recurrence_pattern === "string"
        ? searchBlob.recurrence_pattern
        : null,
    is_cancelled: searchBlob.is_cancelled === true,
    is_sold_out: searchBlob.is_sold_out === true,
    is_postponed: searchBlob.is_postponed === true,
    start_time_unknown: startTimeUnknown,
    is_multi_day: searchBlob.is_multi_day === true,
    is_series_instance: false,
    series_name: null,
    event_type: unescapeOrNull(searchBlob.event_type),
    description_paragraphs: row.description_paragraphs ?? null,
    tags: row.tags ?? null,
    lineup_text: row.lineup_text ?? null,
    embed_urls: embedUrls as EventDetail["event"]["embed_urls"],
  };

  return {
    poster: posterPayload,
    event: eventPayload,
    poster_url: posterUrl,
    poster_media: posterMedia as EventDetail["poster_media"],
    entities: entityRows.map(buildEntity),
    venue_name: unescapeOrNull(searchBlob.venue_name),
    venue_city: unescapeOrNull(searchBlob.venue_city),
    venue_maps_url:
      typeof searchBlob.venue_maps_url === "string"
        ? searchBlob.venue_maps_url
        : null,
  };
}

// ---------------------------------------------------------------------------
// Visual-test mock
// ---------------------------------------------------------------------------

export function buildMockEventDetail(posterId: string): EventDetail {
  const now = new Date().toISOString();
  return {
    poster: {
      poster_id: posterId,
      file_path: "/mock/poster.jpg",
      status: "compiled",
      tags: ["electronic", "dance"],
      user_provided_urls: null,
      ticketing_url: null,
      enriched_at: now,
    },
    event: {
      event_id: posterId,
      title: "Visual Test Event",
      description: "This is a mock event for visual testing.",
      schedule: null,
      event_datetime: now,
      event_datetimes: null,
      event_datetime_ranges: null,
      performers: ["Test Artist 1", "Test Artist 2"],
      pricing: { details: "\u20ac10" },
      event_page_url: null,
      is_recurring: false,
      recurrence_pattern: null,
      is_cancelled: false,
      is_sold_out: false,
      is_postponed: false,
      start_time_unknown: false,
      is_multi_day: false,
      is_series_instance: false,
      series_name: null,
      event_type: null,
      description_paragraphs: null,
      tags: null,
      lineup_text: null,
      embed_urls: null,
    },
    poster_url: buildPosterUrl("mock-poster.jpg"),
    poster_media: [],
    entities: [],
    venue_name: null,
    venue_city: null,
    venue_maps_url: null,
  };
}

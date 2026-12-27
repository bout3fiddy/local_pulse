/**
 * SEO metadata + JSON-LD builder for event pages.
 *
 * Produces the payload consumed by `routes/seo/events.ts` to render the
 * `<title>`, `<meta>`, OG, Twitter, and JSON-LD Event schema tags.
 *
 * The builder intentionally returns a raw JSON-LD *string* (already
 * serialized) — the route then HTML-escapes it via `escapeJsonLdForScriptTag`
 * before embedding it in a `<script>` tag.
 */

import { isRun, SCHEMA_ORG_PERSON, type EventDetail } from "@localpulse/api-contracts";

import { getSettings } from "../../config/env";
import { isDateOnly, parseIsoToDate } from "../../shared/time-utils";
import { buildEventPathFromDetail, toAbsoluteUrl } from "./url";

const DEFAULT_EVENT_DESCRIPTION = "Discover events on Local Pulse.";
const MAX_META_DESCRIPTION_LENGTH = 180;
const DEFAULT_IMAGE_ALT = "Event poster";

const EVENT_TYPE_OFFLINE = "https://schema.org/OfflineEventAttendanceMode";
const EVENT_STATUS_CANCELLED = "https://schema.org/EventCancelled";
const EVENT_STATUS_POSTPONED = "https://schema.org/EventPostponed";
const EVENT_STATUS_SCHEDULED = "https://schema.org/EventScheduled";
const OFFER_AVAILABILITY_IN_STOCK = "https://schema.org/InStock";
const OFFER_AVAILABILITY_SOLD_OUT = "https://schema.org/SoldOut";

export interface EventPageMetadata {
  title: string;
  description: string;
  canonical_path: string;
  canonical_url: string;
  image_url: string | null;
  image_width: number | null;
  image_height: number | null;
  image_alt: string;
  event_datetime_iso: string | null;
  event_datetime_display: string | null;
  venue_name: string | null;
  venue_address: string | null;
  ticket_url: string | null;
  performers: string[];
  json_ld: string | null;
}

function stripNonempty(value: unknown): string | null {
  if (typeof value !== "string") return null;
  const cleaned = value.trim();
  return cleaned.length > 0 ? cleaned : null;
}

function firstNonempty(...candidates: unknown[]): string | null {
  for (const candidate of candidates) {
    const cleaned = stripNonempty(candidate);
    if (cleaned) return cleaned;
  }
  return null;
}

export function normalizeNonemptyStrings(
  values: readonly string[] | null | undefined,
): string[] {
  if (!values) return [];
  const out: string[] = [];
  for (const v of values) {
    const cleaned = stripNonempty(v);
    if (cleaned) out.push(cleaned);
  }
  return out;
}

function trimDescription(value: string | null | undefined): string {
  const text = (value ?? "").trim();
  if (!text) return DEFAULT_EVENT_DESCRIPTION;
  if (text.length <= MAX_META_DESCRIPTION_LENGTH) return text;
  const truncated = text.slice(0, MAX_META_DESCRIPTION_LENGTH - 1).replace(/\s+$/g, "");
  return `${truncated}…`;
}

function resolveTitle(detail: EventDetail): string {
  return firstNonempty(detail.event.title, "Event") ?? "Event";
}

function resolveDescription(detail: EventDetail): string {
  return trimDescription(detail.event.description);
}

function resolveImageUrl(detail: EventDetail, siteUrl: string): string | null {
  const url = stripNonempty(detail.poster_url);
  if (!url) return null;
  if (url.startsWith("http://") || url.startsWith("https://")) return url;
  return toAbsoluteUrl(url, siteUrl);
}

function resolveImageDimensions(
  detail: EventDetail,
): { width: number | null; height: number | null } {
  for (const media of detail.poster_media) {
    if (media.is_primary && media.width && media.height) {
      return { width: media.width, height: media.height };
    }
  }
  for (const media of detail.poster_media) {
    if (
      typeof media.media_type === "string" &&
      media.media_type.startsWith("image") &&
      media.width &&
      media.height
    ) {
      return { width: media.width, height: media.height };
    }
  }
  return { width: null, height: null };
}

function resolveTicketUrl(detail: EventDetail): string | null {
  return firstNonempty(detail.poster.ticketing_url, detail.event.event_page_url);
}

function resolveVenueName(detail: EventDetail): string | null {
  return firstNonempty(detail.venue_name);
}

function resolveVenueAddress(detail: EventDetail): string | null {
  // venue_address currently derives from venue_name.
  return firstNonempty(detail.venue_name);
}

function resolveMapsUrl(detail: EventDetail): string | null {
  return firstNonempty(detail.venue_maps_url);
}

function resolvePerformerNames(detail: EventDetail): string[] {
  return normalizeNonemptyStrings(detail.event.performers);
}

// ---------------------------------------------------------------------------
// Datetime formatting: `Weekday, DD Month YYYY at HH:MM TZ`
// ---------------------------------------------------------------------------

function ensureTimezone(value: string | null | undefined, defaultTz: string): Date | null {
  if (!value) return null;
  if (isDateOnly(value)) return parseIsoToDate(value);
  const hasOffset = /[zZ]$|[+-]\d\d:\d\d$/.test(value);
  const iso = hasOffset ? value : `${value}Z`;
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return null;
  // When the input is naive we treat it as UTC above; for the display
  // string, `Intl` reformats into `defaultTz` below.
  void defaultTz;
  return date;
}

function formatDatetimeDisplay(
  date: Date | null,
  defaultTz: string,
  startTimeUnknown: boolean,
): string | null {
  if (date === null) return null;
  try {
    const parts = new Intl.DateTimeFormat("en-GB", {
      weekday: "long",
      day: "2-digit",
      month: "long",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
      timeZone: defaultTz,
      timeZoneName: "short",
    }).formatToParts(date);
    const lookup: Record<string, string> = {};
    for (const p of parts) lookup[p.type] = p.value;
    const weekday = lookup.weekday ?? "";
    const day = lookup.day ?? "";
    const month = lookup.month ?? "";
    const year = lookup.year ?? "";
    if (startTimeUnknown) return `${weekday}, ${day} ${month} ${year}`;
    const hour = lookup.hour ?? "";
    const minute = lookup.minute ?? "";
    const tz = lookup.timeZoneName ?? "";
    return `${weekday}, ${day} ${month} ${year} at ${hour}:${minute} ${tz}`;
  } catch {
    return null;
  }
}

// ---------------------------------------------------------------------------
// JSON-LD builder
// ---------------------------------------------------------------------------

function buildOffers(
  detail: EventDetail,
  ticketUrl: string | null,
): Array<Record<string, unknown>> {
  if (!ticketUrl) return [];

  const offer: Record<string, unknown> = {
    "@type": "Offer",
    url: ticketUrl,
    availability: detail.event.is_sold_out
      ? OFFER_AVAILABILITY_SOLD_OUT
      : OFFER_AVAILABILITY_IN_STOCK,
  };

  const pricing = detail.event.pricing;
  if (pricing && typeof pricing === "object" && !Array.isArray(pricing)) {
    const p = pricing as Record<string, unknown>;
    if (typeof p.currency === "string" && p.currency.trim()) {
      offer.priceCurrency = p.currency.trim().toUpperCase();
    }
    let priceValue: number | null = null;
    if (typeof p.amount === "number") priceValue = p.amount;
    if (priceValue === null && typeof p.min === "number") priceValue = p.min;
    if (p.free === true) priceValue = 0;
    if (priceValue !== null) offer.price = String(priceValue);
  }

  return [offer];
}

interface ResolvedFields {
  title: string;
  description: string;
  image_url: string | null;
  image_width: number | null;
  image_height: number | null;
  ticket_url: string | null;
  venue_name: string | null;
  venue_address: string | null;
  maps_url: string | null;
  performers: string[];
}

function resolveAllFields(detail: EventDetail, siteUrl: string): ResolvedFields {
  const { width, height } = resolveImageDimensions(detail);
  return {
    title: resolveTitle(detail),
    description: resolveDescription(detail),
    image_url: resolveImageUrl(detail, siteUrl),
    image_width: width,
    image_height: height,
    ticket_url: resolveTicketUrl(detail),
    venue_name: resolveVenueName(detail),
    venue_address: resolveVenueAddress(detail),
    maps_url: resolveMapsUrl(detail),
    performers: resolvePerformerNames(detail),
  };
}

/** Schema.org takes a bare date, which is all we know without a start time. */
function schemaDateFormatter(detail: EventDetail): (date: Date) => string {
  return (date) =>
    detail.event.start_time_unknown
      ? date.toISOString().slice(0, 10)
      : date.toISOString();
}

function buildEventJsonLd(
  detail: EventDetail,
  canonicalUrl: string,
  resolved: ResolvedFields,
): string | null {
  const start = parseIsoToDate(detail.event.event_datetime);
  const toSchemaDate = schemaDateFormatter(detail);
  const venueName = resolved.venue_name;
  if (start === null || !venueName) return null;

  const eventStatus = detail.event.is_cancelled
    ? EVENT_STATUS_CANCELLED
    : detail.event.is_postponed
      ? EVENT_STATUS_POSTPONED
      : EVENT_STATUS_SCHEDULED;

  const location: Record<string, unknown> = {
    "@type": "Place",
    name: venueName,
  };
  if (resolved.venue_address) location.address = resolved.venue_address;
  if (resolved.maps_url) location.url = resolved.maps_url;

  const payload: Record<string, unknown> = {
    "@context": "https://schema.org",
    "@type": "Event",
    name: resolved.title,
    url: canonicalUrl,
    startDate: toSchemaDate(start),
    eventAttendanceMode: EVENT_TYPE_OFFLINE,
    eventStatus,
    location,
  };

  if (resolved.description) payload.description = resolved.description;
  if (resolved.image_url) payload.image = [resolved.image_url];

  const runEnds = (detail.event.event_datetime_ranges ?? []).filter(isRun).map((run) => run.stop);
  const endCandidates = [...(detail.event.event_datetimes ?? []), ...runEnds]
    .map(parseIsoToDate)
    .filter((d): d is Date => d !== null)
    .sort((a, b) => a.getTime() - b.getTime());
  if (endCandidates.length > 0) {
    payload.endDate = toSchemaDate(endCandidates[endCandidates.length - 1]!);
  }

  const offers = buildOffers(detail, resolved.ticket_url);
  if (offers.length > 0) payload.offers = offers;

  const performerNodes = buildPerformerNodes(detail);
  if (performerNodes.length > 0) payload.performer = performerNodes;

  return JSON.stringify(payload);
}

/**
 * `entities[]` take precedence over the legacy flat `performers[]`.
 *
 * Every performer node emits `@type: Person` — `entity_type` is a
 * free-form user taxonomy (AGENTS.md), so we do not pattern-match it to
 * classify nodes as `MusicGroup`/`PerformingGroup`/etc. `Person` is a
 * safe default that always parses as a valid schema.org entity.
 */
function buildPerformerNodes(detail: EventDetail): Array<Record<string, unknown>> {
  if (detail.entities.length > 0) {
    return detail.entities.map((entity) => {
      const node: Record<string, unknown> = {
        "@type": SCHEMA_ORG_PERSON,
        name: entity.name,
      };
      const sameAs = (entity.links ?? [])
        .map((link) => stripNonempty(link.url))
        .filter((url): url is string => url !== null);
      if (sameAs.length > 0) node.sameAs = sameAs;
      return node;
    });
  }
  return normalizeNonemptyStrings(detail.event.performers).map((name) => ({
    "@type": SCHEMA_ORG_PERSON,
    name,
  }));
}

// ---------------------------------------------------------------------------
// Public builder
// ---------------------------------------------------------------------------

export function buildEventPageMetadata(detail: EventDetail): EventPageMetadata {
  const settings = getSettings();
  const siteUrl = settings.services.siteUrl;
  const defaultTz = settings.locale.defaultTimezone;

  const canonicalPath = buildEventPathFromDetail(detail);
  const canonicalUrl = toAbsoluteUrl(canonicalPath, siteUrl);
  const resolved = resolveAllFields(detail, siteUrl);
  const toSchemaDate = schemaDateFormatter(detail);
  const startDatetime = ensureTimezone(detail.event.event_datetime, defaultTz);

  return {
    title: resolved.title,
    description: resolved.description,
    canonical_path: canonicalPath,
    canonical_url: canonicalUrl,
    image_url: resolved.image_url,
    image_width: resolved.image_width,
    image_height: resolved.image_height,
    image_alt: DEFAULT_IMAGE_ALT,
    event_datetime_iso: startDatetime ? toSchemaDate(startDatetime) : null,
    event_datetime_display: formatDatetimeDisplay(
      startDatetime,
      defaultTz,
      detail.event.start_time_unknown,
    ),
    venue_name: resolved.venue_name,
    venue_address: resolved.venue_address,
    ticket_url: resolved.ticket_url,
    performers: resolved.performers,
    json_ld: buildEventJsonLd(detail, canonicalUrl, resolved),
  };
}

/**
 * Escape a serialized JSON-LD payload for inline `<script>` embedding.
 *
 * Replaces `<`, `>`, `&`, and the line/paragraph separators with `\uXXXX`
 * escapes so attacker-controlled strings cannot close the script tag.
 */
export function escapeJsonLdForScriptTag(jsonLd: string): string {
  return jsonLd
    .replace(/</g, "\\u003c")
    .replace(/>/g, "\\u003e")
    .replace(/&/g, "\\u0026")
    .replace(/\u2028/g, "\\u2028")
    .replace(/\u2029/g, "\\u2029");
}

export const __metadataInternals = { trimDescription, firstNonempty };

/**
 * MCP-owned projections — handlers MUST go through these helpers rather
 * than returning raw `EventSummary` / `EventDetail` fields. Decouples the
 * wire contract from the DB-facing read shapes.
 *
 * Keeping projections pure (no I/O, no `getSettings` reads) lets the tool
 * handlers own URL construction + siteUrl access while this module stays
 * mockable in unit tests.
 */
import type {
  EventDetail,
  EventSummary,
  McpCard,
  McpEntitiesSection,
  McpEventSection,
  McpLinksSection,
  McpMediaSection,
} from "@localpulse/api-contracts";
import { CARD_PREVIEWS_CAP, MEDIA_PREVIEWS_CAP } from "@localpulse/api-contracts";

import { parseRawPricing } from "../../events/pricing";

// ---------------------------------------------------------------------------
// Pricing projection — collapses the zoo of historical pricing shapes into
// the strict `{free, amount, min, max, currency}` Card shape. `null` means
// "no pricing info"; free=true + amount=null is a valid combination.
// ---------------------------------------------------------------------------

type McpPricing = McpCard["pricing"];

function toMcpPricing(raw: unknown): McpPricing {
  if (raw === null || raw === undefined) return null;
  const normalized =
    typeof raw === "object" && !Array.isArray(raw)
      ? (raw as Record<string, unknown>)
      : parseRawPricing(raw);
  if (!normalized || Object.keys(normalized).length === 0) return null;

  const free = normalized.free === true;
  const price_unknown = normalized.price_unknown === true;
  const amount = toFiniteNumber(normalized.amount);
  const min = toFiniteNumber(normalized.min);
  const max = toFiniteNumber(normalized.max);
  const currency = toNonEmptyString(normalized.currency);

  // Empty signal: no free flag, no price_unknown flag, no amount, no
  // range → collapse to null so the card doesn't emit a meaningless
  // `{free:false, amount:null, ...}`.
  if (!free && !price_unknown && amount === null && min === null && max === null) {
    return null;
  }

  return { free, amount, min, max, currency, price_unknown };
}

function toFiniteNumber(value: unknown): number | null {
  if (typeof value !== "number" || !Number.isFinite(value)) return null;
  return value;
}

function toNonEmptyString(value: unknown): string | null {
  return typeof value === "string" && value.length > 0 ? value : null;
}

// ---------------------------------------------------------------------------
// Card projection (EventSummary → McpCard)
// ---------------------------------------------------------------------------

export interface CardProjectionContext {
  readonly frontendUrl: string;
}

export function toCard(
  summary: EventSummary,
  ctx: CardProjectionContext,
): McpCard {
  const embeds = summary.embed_urls;
  const previews = embeds.slice(0, CARD_PREVIEWS_CAP).map((e) => e.url);
  return {
    poster_id: summary.poster_id,
    title: summary.title,
    event_datetime: summary.event_datetime,
    start_time_unknown: summary.start_time_unknown,
    venue_name: summary.venue_name,
    venue_city: summary.venue_city,
    tags: Array.isArray(summary.tags) ? summary.tags : [],
    pricing: toMcpPricing(summary.pricing),
    ticketing_url: summary.ticketing_url,
    previews,
    has_more_previews: embeds.length > previews.length,
    frontend_url: ctx.frontendUrl,
  };
}

// ---------------------------------------------------------------------------
// Detail section projections (EventDetail → sectioned MCP shapes)
// ---------------------------------------------------------------------------

function extractEndDatetime(detail: EventDetail): string | null {
  // `events.event_end_datetime` is never populated by the publish pipeline,
  // so we derive end_datetime from the first entry of
  // `event_datetime_ranges` (populated at publish time with {start, stop?}).
  const ranges = detail.event.event_datetime_ranges;
  if (!Array.isArray(ranges) || ranges.length === 0) return null;
  const first = ranges[0];
  const stop = first?.stop;
  return typeof stop === "string" && stop.length > 0 ? stop : null;
}

export function toEventSection(detail: EventDetail): McpEventSection {
  const venueName = detail.venue_name;
  const venueCity = detail.venue_city;
  return {
    poster_id: detail.poster.poster_id,
    title: detail.event.title,
    description: detail.event.description,
    event_datetime: detail.event.event_datetime,
    start_time_unknown: detail.event.start_time_unknown,
    end_datetime: extractEndDatetime(detail),
    tags: Array.isArray(detail.event.tags) ? detail.event.tags : [],
    venue:
      venueName === null && venueCity === null
        ? null
        : { name: venueName, city: venueCity },
    pricing: toMcpPricing(detail.event.pricing),
  };
}

export function toEntitiesSection(detail: EventDetail): McpEntitiesSection {
  return detail.entities.map((e) => ({
    entity_id: e.entity_id,
    name: e.name,
    role: e.event_role,
  }));
}

// Defensive cap on detail-tier media previews — drafts have a per-event
// `MAX_EMBED_URLS` limit at publish time, but older rows predate it. Keeps
// a pathological row from blowing up the wire payload. Cap value +
// `has_more_previews` contract live in `@localpulse/api-contracts/mcp/tools`.
export function toMediaSection(detail: EventDetail): McpMediaSection {
  const embeds = detail.event.embed_urls;
  const embedCount = Array.isArray(embeds) ? embeds.length : 0;
  const previews = Array.isArray(embeds)
    ? embeds
        .slice(0, MEDIA_PREVIEWS_CAP)
        .map((e) => e.url)
        .filter((u): u is string => typeof u === "string")
    : [];
  return {
    poster_image_url: detail.poster_url || null,
    previews,
    // Match the `has_more_previews` signal `toCard` already sets on the
    // Card projection, so agents can detect truncation symmetrically on
    // both the search Card and the Detail payload. `embedCount` uses the
    // raw array length (not `previews.length`) so an invalid embed that
    // failed the string-type filter still contributes to truncation.
    has_more_previews: embedCount > MEDIA_PREVIEWS_CAP,
  };
}

export interface LinksProjectionContext {
  readonly frontendUrl: string;
}

export function toLinksSection(
  detail: EventDetail,
  ctx: LinksProjectionContext,
): McpLinksSection {
  return {
    frontend_url: ctx.frontendUrl,
    ticketing_url: detail.poster.ticketing_url ?? null,
  };
}

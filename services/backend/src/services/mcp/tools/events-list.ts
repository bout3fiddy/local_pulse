/**
 * `localpulse.events.list` handler — structured, read-only catalog listing.
 *
 * Executes SQL `LIMIT $limit + 1 OFFSET $offset` directly (limit up to 1000,
 * unbounded offset) so callers can fetch >163 items in a single call or page
 * arbitrarily deep through the full catalog.
 */
import { z } from "zod";

import {
  EventsListArgsSchema,
  type EventsListResult,
  type McpCard,
} from "@localpulse/api-contracts";

import { getSettings } from "../../../config/env";
import { getPool } from "../../../db/pool";
import { parseIsoDateParam } from "../../../shared/date-filter";
import { listEvents } from "../../events/read-service";
import type { TimeIntent } from "../../events/time-window";
import { buildEventPathFromSearchBlob, toAbsoluteUrl } from "../../seo/url";
import { invalidParams } from "../errors";
import { toCard } from "./projections";

const TIMEZONE_HINT =
  "timezone must be a valid IANA timezone (e.g. Europe/Amsterdam) and requires time_intent.";

const TEXT_TAGS_CAP = 3;

export type EventsListInput = z.infer<typeof EventsListArgsSchema>;
export type { EventsListResult };

export async function handleEventsList(
  input: EventsListInput,
): Promise<EventsListResult> {
  const windowStart = input.date_from ? parseIsoDateParam(input.date_from) : null;
  if (input.date_from && !windowStart) {
    throw invalidParams("date_from must be a valid ISO-8601 date or datetime.");
  }
  const windowEnd = input.date_to
    ? parseIsoDateParam(input.date_to, { inclusiveDateEnd: true })
    : null;
  if (input.date_to && !windowEnd) {
    throw invalidParams("date_to must be a valid ISO-8601 date or datetime.");
  }

  let summaries;
  try {
    summaries = await listEvents({
      sql: getPool(),
      limit: input.limit + 1,
      offset: input.offset,
      city: input.city ?? null,
      event_type: input.kind ?? null,
      free: input.free ?? null,
      time_intent: (input.time_intent ?? null) as TimeIntent | null,
      timezone: input.timezone ?? null,
      window_start: windowStart,
      window_end: windowEnd,
    });
  } catch (error) {
    if (error instanceof Error) {
      const msg = error.message;
      if (/timezone/i.test(msg)) throw invalidParams(TIMEZONE_HINT);
      if (/intent/i.test(msg)) throw invalidParams(msg);
    }
    throw error;
  }

  const hasMore = summaries.length > input.limit;
  const page = summaries.slice(0, input.limit);
  const siteUrl = getSettings().services.siteUrl;
  const results = page.map((summary) => {
    const path = buildEventPathFromSearchBlob({
      posterId: summary.poster_id,
      searchBlob: {
        title: summary.title,
        venue_city: summary.venue_city,
        venue_address: summary.venue_name,
        venue_name: summary.venue_name,
      },
    });
    return toCard(summary, { frontendUrl: toAbsoluteUrl(path, siteUrl) });
  });

  return {
    results,
    offset: input.offset,
    limit: input.limit,
    next_offset: hasMore ? input.offset + input.limit : null,
  };
}

export function toolText(result: EventsListResult): string {
  const count = result.results.length;
  const lines = [`${count} event${count === 1 ? "" : "s"} returned`];
  if (count === 0) {
    lines.push(
      "Tip: omit `kind` for genres, artists, or keywords (it only matches broad event types). Fetch the city/date window without `kind` — or fetch https://localpulse.nl/{city}.json — and filter locally.",
    );
  } else {
    lines.push(
      "Format: title | start (ISO 8601; Z means UTC) | venue, city | price | tags | link",
      ...result.results.map(eventLine),
    );
  }
  if (result.next_offset !== null) {
    lines.push(`More events available: call again with offset=${result.next_offset}.`);
  }
  return lines.join("\n");
}

// Some MCP clients show the model only `content` text and drop
// `structuredContent`, so every event must be readable here. One compact line
// each: a full JSON copy of a large page overflows client result limits.
function eventLine(card: McpCard): string {
  return [
    card.title,
    startText(card),
    [card.venue_name, card.venue_city].filter(Boolean).join(", ") || "venue unknown",
    priceText(card.pricing),
    card.tags.slice(0, TEXT_TAGS_CAP).join(", ") || "no tags",
    card.frontend_url,
  ]
    .map((field) => field.replace(/\s+/g, " ").trim())
    .join(" | ");
}

function startText(card: McpCard): string {
  if (!card.event_datetime) return "date unknown";
  return card.start_time_unknown
    ? `${card.event_datetime} (start time unknown)`
    : card.event_datetime;
}

function priceText(pricing: McpCard["pricing"]): string {
  if (!pricing) return "price unknown";
  if (pricing.free) return "free";
  const { amount, min, max } = pricing;
  const currency = pricing.currency ? `${pricing.currency} ` : "";
  if (min !== null && max !== null && min !== max) return `${currency}${min}-${max}`;
  if (amount !== null) return `${currency}${amount}`;
  if (min !== null) return max === min ? `${currency}${min}` : `from ${currency}${min}`;
  if (max !== null) return `up to ${currency}${max}`;
  return "price unknown";
}

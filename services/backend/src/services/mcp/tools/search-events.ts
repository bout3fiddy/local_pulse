/**
 * `localpulse.search.events` handler — thin projection over WP-05's
 * `searchEvents` read function into the compact MCP card shape.
 *
 * Mirrors `src/local_pulse/mcp/services/tool_handlers_events.py :: search_events_handler`
 * and the helper `compact_event_card` (returns a card-style slice that
 * downstream agents expect).
 *
 * `result.content[0].text` is `"{count} events found"` per the WP-11
 * contract note (Python currently emits a fixed "ok" for every tool;
 * WP-13 will reconcile against live goldens).
 */
import { z } from "zod";

import { SearchEventsArgsSchema } from "@localpulse/api-contracts";

import { getSettings } from "../../../config/env";
import { getPool } from "../../../db/pool";
import type {
  EventSummary,
} from "../../events/read-service";
import { searchEvents } from "../../events/read-service";
import type { TimeIntent } from "../../events/time-window";
import { invalidParams } from "../errors";
import {
  buildEventPathFromSearchBlob,
  toAbsoluteUrl,
} from "../../seo/url";

// MCP caps: max_search_limit + max_search_window (see Python MCPSettings).
// Kept as module-local constants so a later `MCP_*` env-driven settings
// module can take them over without a ripple.
const MAX_SEARCH_LIMIT = 25;
const MAX_SEARCH_WINDOW = 200;

export type SearchEventsInput = z.infer<typeof SearchEventsArgsSchema>;

export interface CompactEventCard {
  poster_id: string;
  title: string;
  event_datetime: string | null;
  location: string | null;
  venue_name: string | null;
  venue_city: string | null;
  genres: string[];
  frontend_url: string;
}

export interface SearchEventsResult {
  results: CompactEventCard[];
  cursor: number;
  next_cursor: number | null;
}

export async function handleSearchEvents(
  input: SearchEventsInput,
): Promise<SearchEventsResult> {
  const cursor = input.cursor;
  const requestLimit = Math.min(input.limit, MAX_SEARCH_LIMIT);

  if (cursor >= MAX_SEARCH_WINDOW) {
    return { results: [], cursor, next_cursor: null };
  }

  const fetchLimit = Math.min(cursor + requestLimit + 1, MAX_SEARCH_WINDOW);

  let summaries;
  try {
    summaries = await searchEvents({
      sql: getPool(),
      query: input.query,
      limit: fetchLimit,
      time_intent: (input.time_intent ?? null) as TimeIntent | null,
      city: input.city ?? null,
      timezone: input.timezone ?? null,
    });
  } catch (error) {
    // Python maps user-input `ValueError` (e.g. `Invalid timezone: …`) to
    // `-32602 invalid_params`. JS has no first-class ValueError — we
    // detect by message substring matching the Python surface.
    if (error instanceof Error && /timezone|intent|cursor/i.test(error.message)) {
      throw invalidParams(error.message);
    }
    throw error;
  }

  const page = summaries.slice(cursor, cursor + requestLimit);
  const hasMore = summaries.length > cursor + requestLimit;
  return {
    results: page.map(compactCard),
    cursor,
    next_cursor: hasMore ? cursor + requestLimit : null,
  };
}

export function toolText(result: SearchEventsResult): string {
  const count = result.results.length;
  return `${count} event${count === 1 ? "" : "s"} found`;
}

function compactCard(summary: EventSummary): CompactEventCard {
  const siteUrl = getSettings().services.siteUrl;
  const path = buildEventPathFromSearchBlob({
    posterId: summary.poster_id,
    searchBlob: {
      title: summary.title,
      venue_city: summary.venue_city,
      venue_address: summary.venue_name,
      venue_name: summary.venue_name,
    },
  });
  return {
    poster_id: summary.poster_id,
    title: summary.title,
    event_datetime: summary.event_datetime ?? null,
    // Python `EventSummary` has no `.location` attribute; `compact_event_card`
    // touches `event.location` which would AttributeError at runtime if
    // ever reached. We mirror the *intended* shape with `null` so agents
    // see a predictable key while the Python bug remains pre-existing.
    location: null,
    venue_name: summary.venue_name ?? null,
    venue_city: summary.venue_city ?? null,
    genres: Array.isArray(summary.tags) ? summary.tags : [],
    frontend_url: toAbsoluteUrl(path, siteUrl),
  };
}

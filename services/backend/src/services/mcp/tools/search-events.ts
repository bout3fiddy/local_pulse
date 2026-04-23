/**
 * `localpulse.search.events` handler — projects `EventSummary[]` into
 * MCP-owned Cards. The Card shape is the wire contract; handlers must
 * never return raw read-service fields.
 *
 * `result.content[0].text` is `"{count} events found"`.
 */
import { z } from "zod";

import {
  SEARCH_CURSOR,
  SearchEventsArgsSchema,
  type SearchEventsResult,
} from "@localpulse/api-contracts";

import { getSettings } from "../../../config/env";
import { getPool } from "../../../db/pool";
import { searchEvents } from "../../events/read-service";
import type { TimeIntent } from "../../events/time-window";
import { invalidParams } from "../errors";
import {
  buildEventPathFromSearchBlob,
  toAbsoluteUrl,
} from "../../seo/url";
import { toCard } from "./projections";

const TIMEZONE_HINT =
  "timezone is only honored when time_intent is set; omit timezone or pass time_intent=today|weekend.";

export type SearchEventsInput = z.infer<typeof SearchEventsArgsSchema>;

// Re-export the contract type so callers importing via this module keep working.
export type { SearchEventsResult };

export async function handleSearchEvents(
  input: SearchEventsInput,
): Promise<SearchEventsResult> {
  const cursor = input.cursor;

  if (cursor >= SEARCH_CURSOR.MAX) {
    return { results: [], cursor, next_cursor: null };
  }

  // `input.limit` is already schema-clamped to SEARCH_LIMIT.MAX; pad by 1 to
  // detect the next-page boundary but never fetch past the search window.
  const fetchLimit = Math.min(cursor + input.limit + 1, SEARCH_CURSOR.MAX);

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
    // Map user-input errors (e.g. `Invalid timezone: …`) to the
    // `-32602 invalid_params` MCP code with agent-teaching copy where
    // we have a pattern match, or the original message as a fallback.
    if (error instanceof Error) {
      const msg = error.message;
      if (/timezone/i.test(msg)) throw invalidParams(TIMEZONE_HINT);
      if (/intent|cursor/i.test(msg)) throw invalidParams(msg);
    }
    throw error;
  }

  const page = summaries.slice(cursor, cursor + input.limit);
  const hasMore = summaries.length > cursor + input.limit;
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
    cursor,
    next_cursor: hasMore ? cursor + input.limit : null,
  };
}

export function toolText(result: SearchEventsResult): string {
  const count = result.results.length;
  return `${count} event${count === 1 ? "" : "s"} found`;
}

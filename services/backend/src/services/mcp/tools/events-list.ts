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
  return `${count} event${count === 1 ? "" : "s"} returned`;
}

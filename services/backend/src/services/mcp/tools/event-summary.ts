/**
 * `localpulse.events.get_summary` handler — compact single-event
 * projection used by MCP cards.
 *
 * Mirrors Python `events_get_summary_handler`. Shape matches
 * `get_event_summary_payload` (title, event_datetime, location,
 * venue_city, frontend_url). Missing event → `-32004 Event not found`.
 *
 * `result.content[0].text` is `"Event: {title}"` per the WP-11 stub
 * contract (Python currently emits `"ok"`; WP-13 reconciles).
 */
import { z } from "zod";

import { EventSummaryArgsSchema } from "@localpulse/api-contracts";

import { getSettings } from "../../../config/env";
import { getPool } from "../../../db/pool";
import { getEventDetail } from "../../events/read-service";
import { buildEventPathFromDetail, toAbsoluteUrl } from "../../seo/url";
import { eventNotFound } from "../errors";

export type EventSummaryInput = z.infer<typeof EventSummaryArgsSchema>;

export interface EventSummaryResult {
  poster_id: string;
  title: string;
  event_datetime: string | null;
  location: string | null;
  venue_city: string | null;
  frontend_url: string;
}

export async function handleEventSummary(
  input: EventSummaryInput,
): Promise<EventSummaryResult> {
  // The Python handler calls `get_event_detail` then projects into a
  // summary — we do the same so we can reuse the SEO URL builder which
  // needs the fully materialized EventDetail.
  const detail = await getEventDetail({
    sql: getPool(),
    poster_id: input.poster_id,
    include_private: false,
  });
  if (!detail) throw eventNotFound();

  const siteUrl = getSettings().services.siteUrl;
  const path = buildEventPathFromDetail(detail);
  return {
    poster_id: input.poster_id,
    title: detail.event.title,
    event_datetime: detail.event.event_datetime ?? null,
    // Python reads `detail.event.location` which is undefined on the
    // `Event` model; mirror the intended shape with `null`.
    location: null,
    venue_city: detail.venue_city ?? null,
    frontend_url: toAbsoluteUrl(path, siteUrl),
  };
}

export function toolText(result: EventSummaryResult): string {
  return `Event: ${result.title}`;
}

/**
 * `localpulse.events.get_detail` handler — sectioned detail with
 * bounded text payloads. Mirrors `events_get_detail_handler` and
 * `get_event_detail_payload`.
 *
 * The `sections` argument filters which top-level slices are returned.
 * Supported sections mirror Python's constant list
 * (`event | poster | media | links`) — excess lengths are rejected with
 * `-32602 invalid_params`.
 *
 * `result.content[0].text` is `"Event: {title}"` per the WP-11 stub
 * contract. WP-13 reconciles to the Python golden.
 */
import { z } from "zod";

import { EventDetailArgsSchema } from "@localpulse/api-contracts";

import { getSettings } from "../../../config/env";
import { getPool } from "../../../db/pool";
import { getEventDetail } from "../../events/read-service";
import { buildEventPathFromDetail, toAbsoluteUrl } from "../../seo/url";
import { eventNotFound, invalidParams } from "../errors";

const MAX_DETAIL_SECTIONS = 6;
const AVAILABLE_DETAIL_SECTIONS = ["event", "poster", "media", "links"] as const;

export type EventDetailInput = z.infer<typeof EventDetailArgsSchema>;

export interface EventDetailResult {
  poster_id: string;
  frontend_url: string;
  sections: Record<string, unknown>;
  available_sections: readonly string[];
}

export async function handleEventDetail(
  input: EventDetailInput,
): Promise<EventDetailResult> {
  if (input.sections.length > MAX_DETAIL_SECTIONS) {
    throw invalidParams(`sections exceeds limit (${MAX_DETAIL_SECTIONS})`);
  }

  const detail = await getEventDetail({
    sql: getPool(),
    poster_id: input.poster_id,
    include_private: false,
  });
  if (!detail) throw eventNotFound();

  const siteUrl = getSettings().services.siteUrl;
  const path = buildEventPathFromDetail(detail);
  const frontendUrl = toAbsoluteUrl(path, siteUrl);

  // Stable ordering + de-duplication, mirroring Python's `dict.fromkeys`.
  const uniqueSections = Array.from(new Set(input.sections));
  const sectionsOut: Record<string, unknown> = {};

  for (const section of uniqueSections) {
    if (section === "event") {
      sectionsOut.event = detail.event;
    } else if (section === "poster") {
      sectionsOut.poster = {
        poster_id: detail.poster.poster_id,
        status: detail.poster.status,
        poster_url: detail.poster_url ?? null,
      };
    } else if (section === "media") {
      sectionsOut.media = detail.poster_media;
    } else if (section === "links") {
      sectionsOut.links = {
        frontend_url: frontendUrl,
        event_page_url: detail.event.event_page_url ?? null,
      };
    }
  }

  return {
    poster_id: input.poster_id,
    frontend_url: frontendUrl,
    sections: sectionsOut,
    available_sections: AVAILABLE_DETAIL_SECTIONS,
  };
}

export function toolText(result: EventDetailResult): string {
  const eventSection = result.sections.event as { title?: string } | undefined;
  const title = eventSection?.title ?? result.poster_id;
  return `Event: ${title}`;
}

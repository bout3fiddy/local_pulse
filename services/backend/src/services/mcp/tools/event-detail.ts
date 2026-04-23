/**
 * `localpulse.events.get_detail` handler — sectioned detail with bounded
 * payloads projected through MCP-owned types (see `./projections.ts`).
 *
 * The `sections` argument filters which top-level slices are returned
 * (`event | entities | media | links`). Excess lengths are rejected with
 * `-32602 invalid_params`.
 *
 * `result.content[0].text` is `"Event: {title}"` per the MCP contract.
 */
import { z } from "zod";

import type { EventDetail } from "@localpulse/api-contracts";
import {
  EVENT_DETAIL_SECTIONS,
  EventDetailArgsSchema,
  type EventDetailResult,
  type EventDetailSection,
} from "@localpulse/api-contracts";

import { getSettings } from "../../../config/env";
import { getPool } from "../../../db/pool";
import { getEventDetail } from "../../events/read-service";
import { buildEventPathFromDetail, toAbsoluteUrl } from "../../seo/url";
import { eventNotFound, invalidParams } from "../errors";
import {
  toEntitiesSection,
  toEventSection,
  toLinksSection,
  toMediaSection,
} from "./projections";

const MAX_DETAIL_SECTIONS = EVENT_DETAIL_SECTIONS.length;

export type EventDetailInput = z.infer<typeof EventDetailArgsSchema>;

// Re-export the contract type so callers importing via this module keep working.
export type { EventDetailResult };

interface SectionContext {
  readonly frontendUrl: string;
}

type SectionWriter = (
  out: EventDetailResult["sections"],
  detail: EventDetail,
  ctx: SectionContext,
) => void;

const SECTION_WRITERS: Record<EventDetailSection, SectionWriter> = {
  event: (out, detail) => {
    out.event = toEventSection(detail);
  },
  entities: (out, detail) => {
    out.entities = toEntitiesSection(detail);
  },
  media: (out, detail) => {
    out.media = toMediaSection(detail);
  },
  links: (out, detail, ctx) => {
    out.links = toLinksSection(detail, ctx);
  },
};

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
  const frontendUrl = toAbsoluteUrl(buildEventPathFromDetail(detail), siteUrl);
  const ctx: SectionContext = { frontendUrl };

  // Stable ordering + de-duplication (first-occurrence wins).
  const uniqueSections = Array.from(new Set(input.sections));
  const sectionsOut: EventDetailResult["sections"] = {};
  for (const section of uniqueSections) {
    SECTION_WRITERS[section](sectionsOut, detail, ctx);
  }

  return {
    poster_id: input.poster_id,
    frontend_url: frontendUrl,
    sections: sectionsOut,
    available_sections: [...EVENT_DETAIL_SECTIONS],
  };
}

export function toolText(result: EventDetailResult): string {
  const title = result.sections.event?.title ?? result.poster_id;
  return `Event: ${title}`;
}

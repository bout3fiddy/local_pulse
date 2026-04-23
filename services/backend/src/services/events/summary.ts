/**
 * Event-summary builder.
 *
 * `buildEventSummary` is a pure function over already-extracted search-blob
 * fields. The row → summary pipeline (parsing JSON, resolving poster URL,
 * grouping media) lives in `detail-service.ts` so both the list and the
 * search path share the same shape.
 */

import type { EventSummary } from "@localpulse/api-contracts";

import { htmlUnescape } from "./html-unescape";
import type { PosterMediaOut } from "./poster-url";
import type { SearchBlobFields } from "./search-blob";

export interface BuildSummaryInput {
  poster_id: string;
  poster_url: string;
  poster_media: PosterMediaOut[];
  fields: SearchBlobFields;
  event_datetime: Date | null;
  event_datetimes: Date[] | null;
  pricing: Record<string, unknown> | null;
  is_rejected: boolean;
  rejection_reason: string | null;
  rejection_details: string | null;
}

function isoOrNull(value: Date | null): string | null {
  return value ? value.toISOString() : null;
}

function isoListOrNull(values: readonly Date[] | null): string[] | null {
  if (!values) return null;
  const out = values.map((v) => v.toISOString());
  return out.length > 0 ? out : null;
}

export function buildEventSummary(input: BuildSummaryInput): EventSummary {
  const rawTitle = input.fields.title ?? "Event";
  const title = htmlUnescape(String(rawTitle));

  return {
    poster_id: input.poster_id,
    title,
    schedule: null,
    event_datetime: isoOrNull(input.event_datetime),
    event_datetimes: isoListOrNull(input.event_datetimes),
    venue_name: input.fields.venue_name,
    venue_city: input.fields.venue_city,
    venue_maps_url: input.fields.venue_maps_url,
    performers: input.fields.performers,
    pricing: (input.pricing as EventSummary["pricing"]) ?? null,
    tags: input.fields.tags.length > 0 ? input.fields.tags : null,
    event_type: input.fields.event_type,
    poster_url: input.poster_url,
    poster_media: input.poster_media,
    embed_urls: input.fields.embed_urls,
    ticketing_url: input.fields.ticketing_url,
    is_recurring: input.fields.is_recurring,
    recurrence_pattern: input.fields.recurrence_pattern,
    is_multi_day: input.fields.is_multi_day,
    is_series_instance: false,
    series_name: null,
    is_rejected: input.is_rejected,
    rejection_reason: input.rejection_reason,
    rejection_details: input.rejection_details,
  };
}

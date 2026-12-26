/**
 * EventPageDocument — JSON representation of a canonical event page.
 *
 * Served with `Content-Type: application/json` when a client content-
 * negotiates `/events/<city>/e/<slug>` or hits the `.json` sibling URL.
 * Distinct from `CompactEventCard` (MCP tool result, kept small) and from
 * `EventDetail` (internal read shape) — the HTTP document is the rich,
 * self-contained view an agent needs to render the page without a second
 * round-trip.
 */
import { z } from "zod";

import { PosterMediaSchema } from "../media/poster-media";
import { EntitySchema, EventDateRangeReadSchema } from "./detail";

export const EventPageDocumentSchema = z.object({
  poster_id: z.string(),
  event_id: z.union([z.string(), z.number()]),
  title: z.string(),
  description: z.string().nullable(),
  canonical_url: z.string(),
  canonical_path: z.string(),
  event_datetime: z.string().nullable(),
  event_datetimes: z.array(z.string()).nullable(),
  event_datetime_ranges: z.array(EventDateRangeReadSchema).nullable(),
  event_datetime_display: z.string().nullable(),
  venue_name: z.string().nullable(),
  venue_city: z.string().nullable(),
  venue_address: z.string().nullable(),
  venue_maps_url: z.string().nullable(),
  performers: z.array(z.string()),
  entities: z.array(EntitySchema),
  tags: z.array(z.string()),
  moods: z.array(z.string()),
  ticket_url: z.string().nullable(),
  embed_urls: z.array(
    z.object({
      url: z.string(),
      platform: z.string(),
      context: z.string().optional(),
    }),
  ),
  poster_url: z.string(),
  poster_image_width: z.number().int().nullable(),
  poster_image_height: z.number().int().nullable(),
  poster_media: z.array(PosterMediaSchema),
  is_cancelled: z.boolean(),
  is_sold_out: z.boolean(),
  is_postponed: z.boolean(),
  start_time_unknown: z.boolean(),
});

export type EventPageDocument = z.infer<typeof EventPageDocumentSchema>;

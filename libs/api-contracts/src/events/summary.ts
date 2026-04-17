/**
 * EventSummary — response shape for list endpoints (landing feed,
 * search results). Mirrors:
 *   - `src/local_pulse/public_runtime/models.py:EventSummary`
 *   - `src/local_pulse/public_runtime/serializers/event_summary.py`
 *   - existing frontend interface in `src/types/event.ts`.
 *
 * Every field with a Python `= None` default is `.nullable()` on the
 * read schema (always emitted, but nullable) rather than
 * `.nullable().optional()` — matches Pydantic serialization + keeps the
 * inferred TS type free of `| undefined`.
 *
 * Datetime fields accept any ISO string here (legacy rows may lack
 * offsets); the stricter `DateTimeAmsterdam` is used on inputs we
 * control.
 */
import { z } from "zod";

import { PricingSummarySchema } from "../shared/pricing";
import { PosterMediaSchema } from "../media/poster-media";

export const EventSummarySchema = z.object({
  poster_id: z.string(),
  title: z.string(),
  schedule: z.array(z.string()).nullable(),
  event_datetime: z.string().nullable(),
  event_datetimes: z.array(z.string()).nullable(),
  venue_name: z.string().nullable(),
  venue_city: z.string().nullable(),
  venue_maps_url: z.string().nullable(),
  performers: z.array(z.string()).nullable(),
  pricing: PricingSummarySchema.nullable(),
  tags: z.array(z.string()).nullable(),
  event_type: z.string().nullable(),
  poster_url: z.string(),
  poster_media: z.array(PosterMediaSchema).default([]),
  is_recurring: z.boolean().default(false),
  recurrence_pattern: z.string().nullable(),
  is_multi_day: z.boolean().default(false),
  is_series_instance: z.boolean().default(false),
  series_name: z.string().nullable(),
  is_rejected: z.boolean().default(false),
  rejection_reason: z.string().nullable(),
  rejection_details: z.string().nullable(),
  /** Present on user-scoped listings (my-posters) to distinguish draft vs published rows. */
  published: z.boolean().optional(),
});

export type EventSummary = z.infer<typeof EventSummarySchema>;

/** Paginated list response. `has_more` is the cursor-pagination flag. */
export const EventsResponseSchema = z.object({
  events: z.array(EventSummarySchema),
  count: z.number().int(),
  has_more: z.boolean(),
  /** Cursor-pagination returns the next opaque cursor when `has_more` is true. */
  next_cursor: z.string().nullable().optional(),
});

export type EventsResponse = z.infer<typeof EventsResponseSchema>;

/**
 * EventSummary — response shape for list endpoints (catalog feed,
 * city feeds, REST list).
 *
 * Every nullable field is `.nullable()` (always emitted, but nullable)
 * rather than `.nullable().optional()`, keeping the inferred TS type
 * free of `| undefined`.
 */
import { z } from "zod";

import { PricingSummarySchema } from "../shared/pricing";
import { PosterMediaSchema } from "../media/poster-media";
import { EventDateRangeReadSchema } from "./detail";

export const EmbedUrlSummarySchema = z.object({
  url: z.string(),
  platform: z.string(),
});

export type EmbedUrlSummary = z.infer<typeof EmbedUrlSummarySchema>;

export const EventSummarySchema = z.object({
  poster_id: z.string(),
  title: z.string(),
  schedule: z.array(z.string()).nullable(),
  event_datetime: z.string().nullable(),
  event_datetimes: z.array(z.string()).nullable(),
  /**
   * Long-running events: one range per opening pattern, instead of every date.
   * `event_datetime` is then the next day it is on; see `shared/date-runs.ts`.
   */
  runs: z.array(EventDateRangeReadSchema).nullable().default(null),
  /** No start time was found; the date fields then hold `YYYY-MM-DD` only. */
  start_time_unknown: z.boolean().default(false),
  venue_name: z.string().nullable(),
  venue_city: z.string().nullable(),
  venue_maps_url: z.string().nullable(),
  performers: z.array(z.string()).nullable(),
  pricing: PricingSummarySchema.nullable(),
  tags: z.array(z.string()).nullable(),
  event_type: z.string().nullable(),
  poster_url: z.string(),
  poster_media: z.array(PosterMediaSchema).default([]),
  embed_urls: z.array(EmbedUrlSummarySchema).default([]),
  ticketing_url: z.string().nullable(),
  is_recurring: z.boolean().default(false),
  recurrence_pattern: z.string().nullable(),
  is_multi_day: z.boolean().default(false),
  is_series_instance: z.boolean().default(false),
  series_name: z.string().nullable(),
  is_rejected: z.boolean().default(false),
  rejection_reason: z.string().nullable(),
  rejection_details: z.string().nullable(),
  published: z.boolean().optional(),
});

export type EventSummary = z.infer<typeof EventSummarySchema>;

/** Paginated list response (SQL offset pagination). */
export const EventsResponseSchema = z.object({
  events: z.array(EventSummarySchema),
  count: z.number().int(),
  has_more: z.boolean(),
  offset: z.number().int().nonnegative().optional(),
  limit: z.number().int().positive().optional(),
  next_offset: z.number().int().nonnegative().nullable().optional(),
});

export type EventsResponse = z.infer<typeof EventsResponseSchema>;

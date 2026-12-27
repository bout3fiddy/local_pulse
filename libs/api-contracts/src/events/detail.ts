/**
 * EventDetail — response shape for `/api/events/{poster_id}`.
 *
 * Every nullable field is `.nullable()` (always emitted, but nullable)
 * rather than `.nullable().optional()`, keeping the inferred TS type
 * free of `| undefined` on those fields.
 */
import { z } from "zod";

import { PosterMediaSchema } from "../media/poster-media";
import { EventDateTimeRead } from "../shared/datetime";

// ---- Entity (read shape) -----------------------------------------
// `entity_id` matches the `entities.entity_id SERIAL PRIMARY KEY`
// column. Link entries stay as plain `{type, url}` (extra keys
// tolerated) so components typed against the minimal shape consume
// them without casts.
const EntityLinkReadSchema = z.object({
  type: z.string(),
  url: z.string(),
});

export const EntitySchema = z.object({
  entity_id: z.number().int(),
  name: z.string(),
  entity_type: z.string(),
  description: z.string().nullable(),
  event_role: z.string().nullable(),
  links: z.array(EntityLinkReadSchema).nullable(),
});

export type Entity = z.infer<typeof EntitySchema>;

// ---- EventDateRange (read shape) ------------------------------------------
// Tolerant by design: historical rows persisted before the strict
// `DateTimeAmsterdam` writer existed may carry `Z` or naive strings. Derived
// from `EventDateTimeRead` (`shared/datetime.ts`) which is the documented
// "writer output OR legacy permissive" union — so writer output always
// round-trips through the read schema verbatim.
export const EventDateRangeReadSchema = z.object({
  start: EventDateTimeRead,
  stop: EventDateTimeRead.nullable().optional(),
  /** ISO weekdays (Monday = 1) on which a long range takes place; see `shared/date-runs.ts`. */
  weekdays: z.array(z.number().int()).nullable().optional(),
  /** Days (`YYYY-MM-DD`) inside the range on which it does not. */
  except: z.array(z.string()).nullable().optional(),
});

export type EventDateRangeRead = z.infer<typeof EventDateRangeReadSchema>;

/** Alias the frontend currently uses for the (start, stop?) tuple shape. */
export type EventDateRange = EventDateRangeRead;

// ---- Event (read shape) ------------------------------------------
export const EventSchema = z.object({
  event_id: z.union([z.string(), z.number()]),
  title: z.string(),
  description: z.string().nullable(),
  schedule: z.array(z.string()).nullable(),
  event_datetime: z.string().nullable(),
  event_datetimes: z.array(z.string()).nullable(),
  event_datetime_ranges: z.array(EventDateRangeReadSchema).nullable().optional(),
  performers: z.array(z.string()).nullable(),
  /** Pricing can be dict, list, or string depending on historical source. */
  pricing: z.unknown(),
  event_page_url: z.string().nullable(),
  is_recurring: z.boolean().default(false),
  recurrence_pattern: z.string().nullable(),
  is_cancelled: z.boolean().default(false),
  is_sold_out: z.boolean().default(false),
  is_postponed: z.boolean().default(false),
  /** No start time was found; every date field then holds `YYYY-MM-DD` only. */
  start_time_unknown: z.boolean().default(false),
  is_multi_day: z.boolean().default(false),
  is_series_instance: z.boolean().default(false),
  series_name: z.string().nullable(),
  // DRIFT #2: required-nullable string.
  event_type: z.string().nullable().optional(),
  moods: z.array(z.string()).nullable().optional(),
  description_paragraphs: z.array(z.string()).nullable().optional(),
  tags: z.array(z.string()).nullable().optional(),
  lineup_text: z.string().nullable().optional(),
  embed_urls: z
    .array(
      z.object({
        url: z.string(),
        platform: z.string(),
        context: z.string().optional(),
      }),
    )
    .nullable()
    .optional(),
});

export type Event = z.infer<typeof EventSchema>;

// ---- Poster (read shape) ----------------------------------------
// `.passthrough()` is deliberate: historical callers supply additional
// mock fields (poster_text, visual_style, etc.) from the pre-enrichment
// model. The new model drops those, but we tolerate them on reads so
// mock fixtures and any third-party clients aren't broken.
export const PosterSchema = z
  .object({
    poster_id: z.string(),
    file_path: z.string().nullable().optional(),
    status: z.string(),
    tags: z.array(z.string()).nullable().optional(),
    user_provided_urls: z.array(z.string()).nullable().optional(),
    ticketing_url: z.string().nullable().optional(),
    enriched_at: z.string().nullable().optional(),
    uploaded_by: z.string().nullable().optional(),
  })
  .passthrough();

export type Poster = z.infer<typeof PosterSchema>;

// ---- EventDetail ------------------------------------------------
export const EventDetailSchema = z.object({
  poster: PosterSchema,
  event: EventSchema,
  poster_url: z.string(),
  poster_media: z.array(PosterMediaSchema).default([]),
  entities: z.array(EntitySchema).default([]),
  venue_name: z.string().nullable(),
  venue_city: z.string().nullable(),
  venue_maps_url: z.string().nullable(),
});

export type EventDetail = z.infer<typeof EventDetailSchema>;

/** Can-edit check response for `/api/poster/{id}/can-edit`. */
export const CanEditResponseSchema = z.object({
  can_edit: z.boolean(),
  reason: z.string(),
});

export type CanEditResponse = z.infer<typeof CanEditResponseSchema>;

/** Poster status polled during ingestion. */
export const PosterStatusSchema = z.object({
  poster_id: z.string(),
  status: z.string(),
  is_ready: z.boolean(),
  is_processing: z.boolean(),
  is_rejected: z.boolean(),
  rejection_reason: z.string().nullable(),
  is_failed: z.boolean(),
  failed_reason: z.string().nullable(),
  title: z.string().nullable(),
});

export type PosterStatus = z.infer<typeof PosterStatusSchema>;

/** User-scoped poster listing row from `/api/my-posters`. */
export const UserPosterSchema = z.object({
  poster_id: z.string(),
  poster_url: z.string(),
  title: z.string().nullable(),
  venue_name: z.string().nullable(),
  venue_city: z.string().nullable(),
  event_date: z.string().nullable(),
  status: z.string(),
  published: z.boolean().optional(),
  created_at: z.string(),
});

export type UserPoster = z.infer<typeof UserPosterSchema>;

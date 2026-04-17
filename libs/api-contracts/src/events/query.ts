/**
 * `GET /api/events` query-parameter schema.
 *
 * DRIFT #1 resolution: cursor-based pagination is the source of truth
 * (mirrors `event_query_repository.py`). The frontend currently sends
 * `offset` — WP-05 handles that call-site migration.
 *
 * DRIFT #4 resolution: `time_intent` uses the CLI superset (`upcoming`
 * included). Frontend adopts the wider enum.
 */
import { z } from "zod";

import { CursorSchema } from "../shared/pagination";

export const TIME_INTENT_VALUES = ["today", "weekend", "upcoming"] as const;
export type TimeIntent = (typeof TIME_INTENT_VALUES)[number];

export const EventsQuerySchema = z.object({
  city: z.string().min(1).max(120).optional(),
  event_type: z.string().max(64).optional(),
  genre: z.string().max(64).optional(),
  venue: z.string().max(200).optional(),
  query: z.string().max(200).optional(),
  time_intent: z.enum(TIME_INTENT_VALUES).optional(),
  timezone: z.string().max(64).optional(),
  limit: z.coerce.number().int().min(1).max(100).optional(),
  cursor: CursorSchema.optional(),
  window_start: z.string().optional(),
});

export type EventsQuery = z.infer<typeof EventsQuerySchema>;

/**
 * `POST /api/events/search` body. Same inputs as EventsQuery but only the
 * fields the backend search route currently accepts.
 */
export const SearchEventsRequestSchema = z.object({
  query: z.string().min(0).max(200),
  limit: z.number().int().min(1).max(100).optional(),
  time_intent: z.enum(TIME_INTENT_VALUES).optional(),
  city: z.string().min(1).max(120).optional(),
  timezone: z.string().max(64).optional(),
  cursor: CursorSchema.optional(),
});

export type SearchEventsRequest = z.infer<typeof SearchEventsRequestSchema>;

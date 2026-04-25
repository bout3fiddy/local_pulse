/**
 * `GET /api/events` query-parameter schema.
 *
 * DRIFT #1 (WP-06): cursor-based pagination is the ONLY pagination mode on
 * this endpoint. `offset` was removed from both the contract and the
 * backend handler — there is no compatibility path.
 *
 * DRIFT #4 (WP-06): `time_intent` on this endpoint uses the public superset
 * (`today | weekend | upcoming`) and derives the tuple from the
 * `TIME_INTENTS` registry in `search/intents.ts`. Backwards-compatibility
 * alias `TIME_INTENT_VALUES` continues to point at the public set.
 */
import { z } from "zod";

import {
  PUBLIC_TIME_INTENTS,
  PublicTimeIntentSchema,
  type PublicTimeIntent,
} from "../search/intents";
import {
  LIST_LIMIT_MAX,
  SEARCH_LIMIT_MAX,
  SEARCH_QUERY_MAX_LENGTH,
} from "../search/limits";
import { CursorSchema } from "../shared/pagination";

/**
 * @deprecated Prefer `PUBLIC_TIME_INTENTS` from `../search/intents`.
 * Kept as a name alias so older imports continue to resolve; the value is
 * identical to `PUBLIC_TIME_INTENTS`.
 */
export const TIME_INTENT_VALUES = PUBLIC_TIME_INTENTS;
export type TimeIntent = PublicTimeIntent;

export const EventsQuerySchema = z.object({
  city: z.string().min(1).max(120).optional(),
  event_type: z.string().max(64).optional(),
  genre: z.string().max(64).optional(),
  venue: z.string().max(200).optional(),
  query: z.string().max(SEARCH_QUERY_MAX_LENGTH).optional(),
  time_intent: PublicTimeIntentSchema.optional(),
  timezone: z.string().max(64).optional(),
  // GET /api/events caps `?limit=` at `LIST_LIMIT_MAX` to keep cursor
  // pagination advanceable; this value mirrors the backend handler's
  // own clamp in `services/backend/src/routes/events.ts`. The narrower
  // `SEARCH_LIMIT_MAX` (100) governs `POST /api/events/search` only.
  limit: z.coerce.number().int().min(1).max(LIST_LIMIT_MAX).optional(),
  cursor: CursorSchema.optional(),
  window_start: z.string().optional(),
});

export type EventsQuery = z.infer<typeof EventsQuerySchema>;

/**
 * `POST /api/events/search` body. Same inputs as EventsQuery but only the
 * fields the backend search route currently accepts.
 */
export const SearchEventsRequestSchema = z.object({
  query: z.string().min(0).max(SEARCH_QUERY_MAX_LENGTH),
  limit: z.number().int().min(1).max(SEARCH_LIMIT_MAX).optional(),
  time_intent: PublicTimeIntentSchema.optional(),
  city: z.string().min(1).max(120).optional(),
  timezone: z.string().max(64).optional(),
  cursor: CursorSchema.optional(),
});

export type SearchEventsRequest = z.infer<typeof SearchEventsRequestSchema>;

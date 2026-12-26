/**
 * `GET /api/events` query-parameter schema (read-only catalog filter).
 */
import { z } from "zod";

import {
  PUBLIC_TIME_INTENTS,
  PublicTimeIntentSchema,
  type PublicTimeIntent,
} from "../search/intents";
import { LIST_LIMIT_MAX } from "../search/limits";

export const TIME_INTENT_VALUES = PUBLIC_TIME_INTENTS;
export type TimeIntent = PublicTimeIntent;

export const EventsQuerySchema = z.object({
  city: z.string().min(1).max(120).optional(),
  kind: z.string().max(64).optional(),
  event_type: z.string().max(64).optional(),
  free: z.union([z.boolean(), z.enum(["true", "false"])]).optional(),
  date_from: z.string().max(64).optional(),
  date_to: z.string().max(64).optional(),
  genre: z.string().max(64).optional(),
  venue: z.string().max(200).optional(),
  time_intent: PublicTimeIntentSchema.optional(),
  timezone: z.string().max(64).optional(),
  limit: z.coerce.number().int().min(1).max(LIST_LIMIT_MAX).optional(),
  offset: z.coerce.number().int().min(0).optional(),
  window_start: z.string().optional(),
});

export type EventsQuery = z.infer<typeof EventsQuerySchema>;

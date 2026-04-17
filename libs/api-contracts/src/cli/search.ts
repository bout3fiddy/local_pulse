/**
 * CLI search — `GET /api/cli/events/search` + `POST /api/cli/events/search`.
 *
 * Uses the DRIFT #4 union `'today' | 'weekend' | 'upcoming'` (CLI superset).
 */
import { z } from "zod";

import { TIME_INTENT_VALUES } from "../events/query";

export const CliSearchRequestSchema = z
  .object({
    query: z.string().min(1).max(200),
    time_intent: z.enum(TIME_INTENT_VALUES).optional(),
    city: z.string().min(1).max(120).optional(),
    timezone: z.string().max(64).optional(),
    limit: z.number().int().min(1).max(25).default(10),
    cursor: z.number().int().min(0).default(0),
  })
  .superRefine((value, ctx) => {
    if (value.timezone && !value.time_intent) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        path: ["timezone"],
        message: "timezone is only supported when time_intent is provided",
      });
    }
  });

export type CliSearchRequest = z.infer<typeof CliSearchRequestSchema>;

/** Compact CLI search card (one row of the response). */
export const CliSearchCardSchema = z.object({
  poster_id: z.string(),
  title: z.string().nullable(),
  event_datetime: z.string().nullable(),
  location: z.string().nullable(),
  venue_name: z.string().nullable(),
  venue_city: z.string().nullable(),
  genres: z.array(z.string()).nullable(),
  frontend_url: z.string(),
});

export type CliSearchCard = z.infer<typeof CliSearchCardSchema>;

export const CliSearchResponseSchema = z.object({
  results: z.array(CliSearchCardSchema),
  cursor: z.number().int().min(0),
  next_cursor: z.number().int().min(0).nullable(),
});

export type CliSearchResponse = z.infer<typeof CliSearchResponseSchema>;

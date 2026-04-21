/**
 * CLI search — `GET /api/cli/events/search` + `POST /api/cli/events/search`.
 *
 * `time_intent` is sourced from `TIME_INTENTS` in `search/intents.ts`; the
 * CLI surface is the public superset (`today | weekend | upcoming`).
 *
 * `location` is intentionally absent from `CliSearchCardSchema` — the
 * backend cannot populate it without reworking `search_blob` (it only
 * stores `venue_name` / `venue_city`) and prior to WP-06 the field was
 * always emitted as `null`. The CLI command dropped its fallback branch
 * in the same WP.
 */
import { z } from "zod";

import { CliTimeIntentSchema } from "../search/intents";

export const CliSearchRequestSchema = z
  .object({
    query: z.string().min(1).max(200),
    time_intent: CliTimeIntentSchema.optional(),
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

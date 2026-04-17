/**
 * `PATCH /api/events/{poster_id}` body.
 *
 * Every field uses `nullableOptional` so the wire contract distinguishes
 * three intents:
 *   - absent       → leave field unchanged
 *   - explicit null → clear field
 *   - value        → set to new value
 *
 * Mirrors `EventPatchPayload` from
 * `services/public-runtime/src/lib/api/events.ts` and the corresponding
 * patch handler on the Python side.
 */
import { z } from "zod";

import { nullableOptional } from "../shared/nullable";
import { EventDateRangeReadSchema } from "./detail";

export const EventPatchSchema = z
  .object({
    title: nullableOptional(z.string().min(1).max(200)),
    description: nullableOptional(z.string().max(1000)),
    description_paragraphs: nullableOptional(z.array(z.string())),
    event_datetime: nullableOptional(z.string()),
    event_datetimes: nullableOptional(z.array(z.string())),
    event_datetime_ranges: nullableOptional(z.array(EventDateRangeReadSchema)),
    ticketing_url: nullableOptional(z.string().max(2000)),
    pricing: nullableOptional(z.record(z.string(), z.unknown())),
    is_cancelled: z.boolean().optional(),
    is_sold_out: z.boolean().optional(),
    is_postponed: z.boolean().optional(),
    tags: nullableOptional(z.array(z.string())),
    venue_name: nullableOptional(z.string().min(1).max(200)),
    venue_city: nullableOptional(z.string().max(100)),
    event_type: nullableOptional(z.string().max(64)),
    lineup_text: nullableOptional(z.string().max(2000)),
    embed_urls: nullableOptional(
      z.array(
        z.object({
          url: z.string(),
          platform: z.string(),
          context: z.string().optional(),
        }),
      ),
    ),
  })
  .strict();

export type EventPatch = z.infer<typeof EventPatchSchema>;

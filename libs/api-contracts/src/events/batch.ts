/**
 * `POST /api/events/batch` request shape.
 *
 * WP-06: batch cap aligned contract ↔ route at 100 (previous drift was
 * contract 100 vs backend route 10). The backend route now imports
 * `BATCH_MAX_POSTER_IDS` from this module rather than hard-coding 10.
 *
 * The response is a `Record<poster_id, EventDetail>` — see
 * `events/detail.ts` for the value schema.
 */
import { z } from "zod";

import { BATCH_MAX_POSTER_IDS } from "../search/limits";

import { EventDetailSchema } from "./detail";

export const BatchEventDetailRequestSchema = z.object({
  poster_ids: z.array(z.string()).min(1).max(BATCH_MAX_POSTER_IDS),
});

export type BatchEventDetailRequest = z.infer<typeof BatchEventDetailRequestSchema>;

export const BatchEventDetailResponseSchema = z.record(z.string(), EventDetailSchema);

export type BatchEventDetailResponse = z.infer<typeof BatchEventDetailResponseSchema>;

/**
 * `POST /api/events/batch` request shape.
 *
 * Cap is `BATCH_MAX_POSTER_IDS = 100` — imported by the backend route
 * so the contract and runtime cannot drift.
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

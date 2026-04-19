/**
 * `POST /api/events/batch` request shape.
 *
 * The backend accepts up to 100 poster_ids in a single batch. The response
 * is a `Record<poster_id, EventDetail>` — see `events/detail.ts` for the
 * value schema.
 */
import { z } from "zod";

import { EventDetailSchema } from "./detail";

export const BatchEventDetailRequestSchema = z.object({
  poster_ids: z.array(z.string()).min(1).max(100),
});

export type BatchEventDetailRequest = z.infer<typeof BatchEventDetailRequestSchema>;

export const BatchEventDetailResponseSchema = z.record(z.string(), EventDetailSchema);

export type BatchEventDetailResponse = z.infer<typeof BatchEventDetailResponseSchema>;

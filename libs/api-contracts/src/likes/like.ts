/**
 * Like endpoints — `/api/events/{poster_id}/like` and batch variant.
 *
 * Mirrors `services/public-runtime/src/lib/api/likes.ts` and the Python
 * side. `liked` + `count` are always present.
 */
import { z } from "zod";

export const LikeStatusSchema = z.object({
  liked: z.boolean(),
  count: z.number().int().min(0),
});

export type LikeStatus = z.infer<typeof LikeStatusSchema>;

export const LikeBatchRequestSchema = z.object({
  poster_ids: z.array(z.string()).min(1).max(200),
});

export type LikeBatchRequest = z.infer<typeof LikeBatchRequestSchema>;

export const LikeBatchItemSchema = z.object({
  poster_id: z.string(),
  liked: z.boolean(),
  count: z.number().int().min(0),
});

export type LikeBatchItem = z.infer<typeof LikeBatchItemSchema>;

export const LikeBatchResponseSchema = z.object({
  items: z.array(LikeBatchItemSchema),
});

export type LikeBatchResponse = z.infer<typeof LikeBatchResponseSchema>;

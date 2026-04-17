/**
 * Poster media — mirrors
 * `src/local_pulse/public_runtime/models.py:PosterMedia`
 * and the frontend interface in `services/public-runtime/src/types/event.ts`.
 *
 * Used by event summary, event detail, draft media list, and the PATCH
 * media sync endpoint.
 */
import { z } from "zod";

export const MEDIA_TYPES = ["image", "video"] as const;
export type MediaType = (typeof MEDIA_TYPES)[number];

export const PosterMediaSchema = z.object({
  id: z.string(),
  poster_id: z.string(),
  media_type: z.enum(MEDIA_TYPES),
  storage_path: z.string().nullable().optional(),
  preview_path: z.string().nullable().optional(),
  sort_order: z.number().int(),
  is_primary: z.boolean(),
  width: z.number().int().nullable().optional(),
  height: z.number().int().nullable().optional(),
  duration_seconds: z.number().nullable().optional(),
  media_url: z.string().nullable(),
  preview_url: z.string().nullable(),
});

export type PosterMedia = z.infer<typeof PosterMediaSchema>;

export const MediaSyncItemSchema = z.object({
  id: z.string(),
  sort_order: z.number().int(),
  is_primary: z.boolean(),
});

export type MediaSyncItem = z.infer<typeof MediaSyncItemSchema>;

export const MediaListSyncSchema = z.object({
  media: z.array(MediaSyncItemSchema),
});

export type MediaListSync = z.infer<typeof MediaListSyncSchema>;

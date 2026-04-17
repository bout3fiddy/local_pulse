/**
 * Draft media — mirrors `DraftMedia` + `DraftMediaSyncItem` from
 * `services/public-runtime/src/lib/api/drafts.ts`.
 */
import { z } from "zod";

import { MEDIA_TYPES, MediaListSyncSchema } from "../media/poster-media";

export const DraftMediaSchema = z.object({
  id: z.string(),
  draft_id: z.string(),
  media_type: z.enum(MEDIA_TYPES),
  storage_path: z.string(),
  preview_path: z.string().nullable(),
  sort_order: z.number().int(),
  is_primary: z.boolean(),
  media_url: z.string().nullable(),
  preview_url: z.string().nullable(),
});

export type DraftMedia = z.infer<typeof DraftMediaSchema>;

/** Re-export the sync body shape (identical between draft and poster media). */
export { MediaListSyncSchema };

/**
 * Signed-URL pairing the upload flow gets back from
 * `POST /api/drafts/{id}/media/signed-url` (or the equivalent endpoint)
 * and uses for client-side direct-to-R2 PUTs.
 */
export const SignedUrlPairSchema = z.object({
  upload_url: z.string(),
  storage_path: z.string(),
  headers: z.record(z.string(), z.string()).optional(),
  expires_at: z.string().optional(),
});

export type SignedUrlPair = z.infer<typeof SignedUrlPairSchema>;

/**
 * Draft shapes — read/write surface for `/api/drafts/*`.
 *
 * Mirrors the TS interfaces in `services/public-runtime/src/lib/api/drafts.ts`
 * and the CLI read types in `packages/lp-cli/src/lib/cli-read-types.ts`.
 */
import { z } from "zod";

import { EventDraftDataSchema } from "./event-draft-data";

export const DRAFT_STATUSES = ["uploading", "processing", "ready", "failed"] as const;
export const DraftStatusSchema = z.enum(DRAFT_STATUSES);
export type DraftStatus = (typeof DRAFT_STATUSES)[number];

/** The full draft row returned from `GET /api/drafts/{id}`. */
export const DraftSchema = z.object({
  id: z.string(),
  user_email: z.string(),
  urls: z.array(z.string()).nullable().optional(),
  ticket_url: z.string().nullable().optional(),
  location_hint: z.string().nullable().optional(),
  extra_context: z.string().nullable().optional(),
  status: DraftStatusSchema.optional(),
  error_message: z.string().nullable().optional(),
  metadata: z.record(z.string(), z.unknown()).nullable().optional(),
  /** Draft autosaves the full `EventDraftData` JSON here. */
  event_data: EventDraftDataSchema.nullable().optional(),
  /** Signed URL to the primary full-resolution draft media (lightbox / click-through). */
  primary_media_url: z.string().nullable().optional(),
  /** Signed URL to the small 480px WebP thumb for dashboard cards. */
  primary_media_preview_url: z.string().nullable().optional(),
  created_at: z.string(),
  updated_at: z.string(),
});

export type Draft = z.infer<typeof DraftSchema>;

/** PATCH body for `/api/drafts/{id}` (partial update). */
export const DraftInputSchema = z
  .object({
    urls: z.array(z.string()).optional(),
    ticket_url: z.string().nullable().optional(),
    location_hint: z.string().nullable().optional(),
    extra_context: z.string().nullable().optional(),
    status: DraftStatusSchema.optional(),
    error_message: z.string().nullable().optional(),
    metadata: z.record(z.string(), z.unknown()).nullable().optional(),
    event_data: EventDraftDataSchema.nullable().optional(),
  })
  .strict();

export type DraftInput = z.infer<typeof DraftInputSchema>;

/** GET /api/drafts — array form used by the frontend dashboard. */
export const DraftListResponseSchema = z.array(DraftSchema);
export type DraftListResponse = z.infer<typeof DraftListResponseSchema>;

/** Compact row used by the CLI `drafts list` command. */
export const DraftRowSchema = z.object({
  id: z.string(),
  status: DraftStatusSchema,
  error_message: z.string().nullable().optional(),
  metadata: z
    .object({
      event_title: z.string().optional(),
      venue_name: z.string().optional(),
      poster_id: z.string().optional(),
    })
    .passthrough()
    .nullable()
    .optional(),
  created_at: z.string(),
  updated_at: z.string(),
});

export type DraftRow = z.infer<typeof DraftRowSchema>;

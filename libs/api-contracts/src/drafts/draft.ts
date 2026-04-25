/**
 * Draft shapes — read/write surface for `/api/drafts/*`.
 */
import { z } from "zod";

import { EventDraftDataReadSchema, EventDraftDataSchema } from "./event-draft-data";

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
  /** Draft autosaves the full `EventDraftData` JSON here. Reads use
   * the lenient `EventDraftDataReadSchema` so historical rows persisted
   * before the cross-field refinements (`is_cancelled && is_sold_out`,
   * `pricing.free && amount > 0`) were introduced still deserialize.
   * Saves still go through the strict `EventDraftDataSchema` via
   * `DraftInputSchema.event_data`. */
  event_data: EventDraftDataReadSchema.nullable().optional(),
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
    /** Optional SHA-256 hex of the primary poster bytes. The CLI + webapp
     * compute this before calling POST /api/drafts; the backend uses it to
     * collapse duplicate active drafts for the same user into the existing
     * row (see the idx_poster_drafts_user_poster_sha_active partial unique
     * index). 64-char lowercase hex. Ignored on PATCH. */
    primary_poster_sha256: z
      .string()
      .regex(/^[0-9a-f]{64}$/, "primary_poster_sha256 must be 64-char lowercase hex")
      .nullable()
      .optional(),
  })
  .strict();

export type DraftInput = z.infer<typeof DraftInputSchema>;

/** Response envelope for POST /api/drafts when the server returned an
 * existing active draft instead of creating a new row (Fix 5). The client
 * should continue editing the returned draft rather than inserting a
 * duplicate. */
export const DraftCollisionEnvelopeSchema = z.object({
  draft: DraftSchema,
  collision: z.literal("existing"),
});
export type DraftCollisionEnvelope = z.infer<typeof DraftCollisionEnvelopeSchema>;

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

/**
 * `POST /api/drafts/{id}/publish` response + duplicate error shape.
 *
 * On success, the publish route returns the canonical event URL. On the
 * 409 duplicate branch, the backend returns a structured `detail` object
 * with `code="duplicate_event"`, an action-bearing `message`, and the
 * existing `poster_id` (and `event_url` when resolved) so the caller can
 * navigate the user to the existing event page.
 *
 * The duplicate code is `duplicate_event` on both the wire and the
 * typed `PublishErrorCode` — keep them aligned, no aliases.
 */
import { z } from "zod";

export const PublishResponseSchema = z.object({
  status: z.string(),
  poster_id: z.string(),
  event_url: z.string(),
  is_duplicate: z.boolean(),
});

export type PublishResponse = z.infer<typeof PublishResponseSchema>;

/** 409 duplicate shape returned as `{ detail: { code, message?, details } }`. */
export const PublishDuplicateErrorSchema = z.object({
  detail: z.object({
    code: z.literal("duplicate_event"),
    message: z.string().optional(),
    details: z.object({
      poster_id: z.string(),
      event_url: z.string().optional(),
      /** Submitted starts already live; any others can be published alone. */
      live_starts: z.array(z.string()).optional(),
    }),
  }),
});

export type PublishDuplicateError = z.infer<typeof PublishDuplicateErrorSchema>;

/**
 * `POST /api/drafts/{id}/publish` response + duplicate error shape.
 *
 * On success, the publish route returns the canonical event URL. On the
 * 409 duplicate branch, the backend returns a structured `detail` object
 * with `code="duplicate_event"`, an action-bearing `message`, and the
 * existing `poster_id` (and `event_url` when resolved) so the caller can
 * navigate the user to the existing event page.
 *
 * Code reconciliation: prior to WP-07 the route handler emitted
 * `code: "duplicate"` while the typed `PublishErrorCode` declared
 * `duplicate_event`. WP-07 unifies both on `duplicate_event`.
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
    }),
  }),
});

export type PublishDuplicateError = z.infer<typeof PublishDuplicateErrorSchema>;

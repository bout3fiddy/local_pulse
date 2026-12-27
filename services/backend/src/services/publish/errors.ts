/**
 * Typed publish errors.
 *
 * Each error carries the HTTP status + error code that the route handler
 * maps to the response envelope. `PublishDuplicateError` is special: the
 * route layer converts it to a 409 with the structured
 * `{detail: {code: "duplicate_event", message, details: {poster_id, event_url?}}}` envelope required
 * by the CLI and frontend (see `libs/api-contracts/src/drafts/publish.ts`).
 */

import type { BackendErrorCode } from "@localpulse/api-contracts";

export type PublishErrorCode = Extract<
  BackendErrorCode,
  | "publish_error"
  | "draft_not_found"
  | "invalid_event_data"
  | "missing_draft_media"
  | "duplicate_event"
>;

export class PublishError extends Error {
  readonly statusCode: number;
  readonly errorCode: PublishErrorCode;
  readonly details: Record<string, unknown>;

  constructor(
    message: string,
    opts: {
      statusCode?: number;
      errorCode?: PublishErrorCode;
      details?: Record<string, unknown>;
    } = {},
  ) {
    super(message);
    this.name = "PublishError";
    this.statusCode = opts.statusCode ?? 500;
    this.errorCode = opts.errorCode ?? "publish_error";
    this.details = opts.details ?? {};
  }
}

export class DraftNotFoundError extends PublishError {
  readonly draftId: string | null;
  constructor(draftId: string | null = null, message?: string) {
    const resolvedMessage =
      message ??
      (draftId
        ? `Draft ${draftId} not found — it may be deleted or owned by a different account.`
        : "Draft not found.");
    super(resolvedMessage, { statusCode: 404, errorCode: "draft_not_found" });
    this.name = "DraftNotFoundError";
    this.draftId = draftId;
  }
}

export class InvalidEventDataError extends PublishError {
  constructor(message: string, details?: Record<string, unknown>) {
    super(message, { statusCode: 422, errorCode: "invalid_event_data", details });
    this.name = "InvalidEventDataError";
  }
}

export class MissingDraftMediaError extends PublishError {
  constructor(
    message = "Draft has no media attached.",
  ) {
    super(message, { statusCode: 422, errorCode: "missing_draft_media" });
    this.name = "MissingDraftMediaError";
  }
}

/**
 * 409 duplicate — the dedupe service found a strong match. The route
 * layer emits the byte-exact structured envelope defined by
 * `PublishDuplicateErrorSchema`. `eventUrl` is the canonical path of
 * the existing event, surfaced so CLI/agent callers can point users at
 * the live page without a second round-trip.
 */
export class PublishDuplicateError extends PublishError {
  readonly posterId: string;
  readonly similarity: number;
  readonly eventUrl: string | null;
  /** Submitted starts that are already live. Fewer than were submitted
   * means the rest can be published on their own. */
  readonly liveStarts: readonly string[];

  constructor(args: {
    posterId: string;
    similarity: number;
    eventUrl?: string | null;
    liveStarts?: readonly string[];
  }) {
    const eventUrl = args.eventUrl ?? null;
    const liveStarts = args.liveStarts ?? [];
    const message = eventUrl
      ? `This event matches existing event ${eventUrl} on venue + start_date + title (similarity ${args.similarity.toFixed(2)}).`
      : `This event matches existing poster ${args.posterId} on venue + start_date + title (similarity ${args.similarity.toFixed(2)}).`;
    super(message, {
      statusCode: 409,
      errorCode: "duplicate_event",
      details: {
        poster_id: args.posterId,
        similarity: args.similarity,
        ...(eventUrl ? { event_url: eventUrl } : {}),
        ...(liveStarts.length > 0 ? { live_starts: liveStarts } : {}),
      },
    });
    this.name = "PublishDuplicateError";
    this.posterId = args.posterId;
    this.similarity = args.similarity;
    this.eventUrl = eventUrl;
    this.liveStarts = liveStarts;
  }
}

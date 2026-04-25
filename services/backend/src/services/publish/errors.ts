/**
 * Typed publish errors.
 *
 * Each error carries the HTTP status + error code that the route handler
 * maps to the response envelope. `PublishDuplicateError` is special: the
 * route layer converts it to a 409 with the structured
 * `{detail: {code: "duplicate_event", message, details: {poster_id, event_url?}}}` envelope required
 * by the CLI and frontend (see `libs/api-contracts/src/drafts/publish.ts`).
 */

import type { BackendErrorCode } from "../../shared/error-codes";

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
        ? `Draft ${draftId} not found — it may be deleted or owned by a different account. Run \`localpulse drafts list --json\` to see available drafts.`
        : "Draft not found — run `localpulse drafts list --json` to see available drafts.");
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
    message = "Draft has no media attached — upload a poster via `POST /api/drafts/:id/media` (or `localpulse publish event.json poster.jpg` end-to-end) before publishing.",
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

  constructor(args: {
    posterId: string;
    similarity: number;
    eventUrl?: string | null;
  }) {
    const eventUrl = args.eventUrl ?? null;
    const message = eventUrl
      ? `This event matches existing event ${eventUrl} on venue + start_date + title (similarity ${args.similarity.toFixed(2)}). Skip the publish, or edit the existing event with \`localpulse edit ${args.posterId}\`.`
      : `This event matches existing poster ${args.posterId} on venue + start_date + title (similarity ${args.similarity.toFixed(2)}). Skip the publish, or edit the existing event with \`localpulse edit ${args.posterId}\`.`;
    super(message, {
      statusCode: 409,
      errorCode: "duplicate_event",
      details: {
        poster_id: args.posterId,
        similarity: args.similarity,
        ...(eventUrl ? { event_url: eventUrl } : {}),
      },
    });
    this.name = "PublishDuplicateError";
    this.posterId = args.posterId;
    this.similarity = args.similarity;
    this.eventUrl = eventUrl;
  }
}

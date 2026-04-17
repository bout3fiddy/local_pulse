/**
 * Typed publish errors — port of `PublishError` subclasses in
 * `src/local_pulse/ingestion/core/publish_service.py`.
 *
 * Each error carries the HTTP status + error code that the route handler
 * maps to the response envelope. `PublishDuplicateError` is special: the
 * route layer converts it to a 409 with the structured
 * `{detail: {code: "duplicate", details: {poster_id}}}` envelope required
 * by the CLI and frontend (see `libs/api-contracts/src/drafts/publish.ts`).
 */

export type PublishErrorCode =
  | "publish_error"
  | "draft_not_found"
  | "invalid_event_data"
  | "missing_draft_media"
  | "duplicate_event";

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
  constructor(message = "Draft not found") {
    super(message, { statusCode: 404, errorCode: "draft_not_found" });
    this.name = "DraftNotFoundError";
  }
}

export class InvalidEventDataError extends PublishError {
  constructor(message: string, details?: Record<string, unknown>) {
    super(message, { statusCode: 422, errorCode: "invalid_event_data", details });
    this.name = "InvalidEventDataError";
  }
}

export class MissingDraftMediaError extends PublishError {
  constructor(message = "Draft has no media") {
    super(message, { statusCode: 422, errorCode: "missing_draft_media" });
    this.name = "MissingDraftMediaError";
  }
}

/**
 * 409 duplicate — the dedupe service found a strong match. The route
 * layer emits the byte-exact structured envelope defined by
 * `PublishDuplicateErrorSchema`.
 */
export class PublishDuplicateError extends PublishError {
  readonly posterId: string;
  readonly similarity: number;

  constructor(args: { posterId: string; similarity: number }) {
    super("Duplicate event detected", {
      statusCode: 409,
      errorCode: "duplicate_event",
      details: { poster_id: args.posterId, similarity: args.similarity },
    });
    this.name = "PublishDuplicateError";
    this.posterId = args.posterId;
    this.similarity = args.similarity;
  }
}

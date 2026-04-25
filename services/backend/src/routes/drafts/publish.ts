/**
 * `POST /api/drafts/{id}/publish` — synchronous publish endpoint.
 *
 * On success returns:
 *   { status: "published", poster_id, event_url, is_duplicate }
 *
 * On a strong metadata match throws 409 with the byte-exact structured
 * envelope required by `PublishDuplicateErrorSchema`:
 *   { detail: { code: "duplicate_event", message, details: { poster_id, event_url? } } }
 * `event_url` is included when the existing poster row can be resolved;
 * agents/CLI surface it so the caller can point at the live event.
 *
 * WP-08 will fold further draft routes onto the app; this module only
 * registers the publish endpoint and uses the canonical `publishDraft`
 * service function.
 */

import type { Hono } from "hono";

import type { AppEnv } from "../../app/createApp";
import { getSettings } from "../../config/env";
import { getPool } from "../../db/pool";
import { authRequired } from "../../middleware/auth";
import { isUuid } from "../../shared/uuid";
import {
  PublishDuplicateError,
  PublishError,
} from "../../services/publish/errors";
import { publishDraft } from "../../services/publish";
import type { PublishOptions } from "../../services/publish";
import type { AsyncStorageClient } from "../../storage/async";
import { createAsyncR2Client } from "../../storage/async-s3";
import { draftNotFoundInvalidUuid } from "../../shared/error-builders";
import { AuthErrorMessages } from "../../shared/error-messages";
import { simpleError, structuredError } from "../../shared/error-responses";

export interface RegisterPublishRouteOptions {
  /** Inject a storage client (tests / local-mode). Defaults to the R2 client. */
  readonly storage?: AsyncStorageClient;
  /** Override publish options (tests). Defaults come from settings. */
  readonly optionsOverride?: Partial<PublishOptions>;
}

/**
 * Build `PublishOptions` from live settings. Buckets default to the
 * canonical drafts bucket (media) and the posters bucket (`r2.bucketName`).
 */
export function buildPublishOptions(): PublishOptions {
  const settings = getSettings();
  return {
    draftsBucket: settings.media.draftsBucketName || null,
    postersBucket: settings.r2.bucketName ?? null,
    dedupe: {
      strongMatchThreshold: settings.dedupe.strongMatchThreshold,
      maxCandidates: settings.dedupe.maxCandidates,
      dateWindowHours: settings.dedupe.dateWindowHours,
    },
  };
}

export function registerPublishRoute(
  app: Hono<AppEnv>,
  opts: RegisterPublishRouteOptions = {},
): void {
  app.post(
    "/api/drafts/:draftId/publish",
    authRequired(),
    async (c) => {
      const user = c.get("user");
      if (!user) return c.json(simpleError(AuthErrorMessages.NOT_AUTHENTICATED), 401);

      const draftId = c.req.param("draftId");
      if (!isUuid(draftId)) return c.json(draftNotFoundInvalidUuid(draftId), 404);
      const sql = getPool();
      const storage = opts.storage ?? createAsyncR2Client();
      const options: PublishOptions = {
        ...buildPublishOptions(),
        ...opts.optionsOverride,
      };

      try {
        const result = await publishDraft(
          { sql, storage, options },
          { draftId, userEmail: user.email },
        );
        return c.json(
          {
            status: "published",
            poster_id: result.poster_id,
            event_url: result.event_url,
            is_duplicate: result.is_duplicate,
          },
          200,
        );
      } catch (err) {
        if (err instanceof PublishDuplicateError) {
          // 409 envelope shape pinned by `PublishDuplicateErrorSchema`.
          // `event_url` is omitted (not nulled) when unresolved.
          return c.json(
            structuredError(
              "duplicate_event",
              {
                poster_id: err.posterId,
                ...(err.eventUrl ? { event_url: err.eventUrl } : {}),
              },
              err.message,
            ),
            409,
          );
        }
        if (err instanceof PublishError) {
          return c.json(
            structuredError(err.errorCode, err.details, err.message),
            err.statusCode as 400 | 404 | 409 | 422 | 500,
          );
        }
        console.error(
          `[publish] unhandled error for draft ${draftId}:`,
          err,
        );
        return c.json(
          simpleError(
            `Publish pipeline failed unexpectedly for draft ${draftId} (see server logs). Retry safe in 30s; if the same draft keeps failing, run \`localpulse drafts lint <event.json>\` to recheck the payload.`,
          ),
          500,
        );
      }
    },
  );
}

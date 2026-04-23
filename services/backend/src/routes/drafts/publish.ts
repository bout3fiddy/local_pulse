/**
 * `POST /api/drafts/{id}/publish` — synchronous publish endpoint.
 *
 * On success returns:
 *   { status: "published", poster_id, event_url, is_duplicate }
 *
 * On a strong metadata match throws 409 with the byte-exact structured
 * envelope required by `PublishDuplicateErrorSchema`:
 *   { detail: { code: "duplicate", details: { poster_id, event_url? } } }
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
      if (!user) return c.json(simpleError("Not authenticated"), 401);

      const draftId = c.req.param("draftId");
      if (!isUuid(draftId)) return c.json(simpleError("Draft not found"), 404);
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
          // 409 with byte-exact envelope — see PublishDuplicateErrorSchema.
          // `event_url` is omitted when the publish service couldn't
          // resolve the existing poster (missing row / race) rather than
          // serialized as null.
          return c.json(
            structuredError("duplicate", {
              poster_id: err.posterId,
              ...(err.eventUrl ? { event_url: err.eventUrl } : {}),
            }),
            409,
          );
        }
        if (err instanceof PublishError) {
          // Other typed publish errors carry HTTP status + code.
          return c.json(
            structuredError(err.errorCode, err.details),
            err.statusCode as 400 | 404 | 409 | 422 | 500,
          );
        }
        console.error(
          `[publish] unhandled error for draft ${draftId}:`,
          err,
        );
        return c.json(simpleError("Failed to publish draft"), 500);
      }
    },
  );
}

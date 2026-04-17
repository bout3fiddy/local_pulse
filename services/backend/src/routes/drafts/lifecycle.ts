/**
 * Draft lifecycle routes — retry only. Publish is owned by
 * `routes/drafts/publish.ts` (WP-10) and mounted by the parent
 * `registerDraftRoutes` helper.
 *
 * Port of `POST /api/drafts/{draftId}/retry` in
 * `src/local_pulse/public_runtime/api/draft_routes.py`. The Python path
 * aliased retry to publish; we keep the alias contract — the CLI / UI
 * will POST to `/retry` after a failed upload and expect the same
 * published-event response shape on success.
 */

import type { Hono } from "hono";

import type { AppEnv } from "../../app/createApp";
import { authRequired } from "../../middleware/auth";
import { isUuid } from "../../shared/uuid";
import {
  PublishDuplicateError,
  PublishError,
} from "../../services/publish/errors";
import { publishDraft } from "../../services/publish";
import { simpleError, structuredError } from "../../shared/error-responses";
import type { DraftsRouteDeps } from "./crud";
import { buildPublishOptions } from "./publish";

export function registerDraftLifecycleRoutes(
  app: Hono<AppEnv>,
  deps: DraftsRouteDeps,
): void {
  app.post("/api/drafts/:draftId/retry", authRequired(), async (c) => {
    const user = c.get("user");
    if (!user) return c.json(simpleError("Not authenticated"), 401);

    const draftId = c.req.param("draftId");
    if (!isUuid(draftId)) return c.json(simpleError("Draft not found"), 404);
    const options = buildPublishOptions();
    try {
      const result = await publishDraft(
        { sql: deps.sql, storage: deps.storage, options },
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
        return c.json(
          structuredError("duplicate", { poster_id: err.posterId }),
          409,
        );
      }
      if (err instanceof PublishError) {
        return c.json(
          structuredError(err.errorCode, err.details),
          err.statusCode as 400 | 404 | 409 | 422 | 500,
        );
      }
      console.error(
        `[drafts] retry: unhandled error for draft ${draftId}:`,
        err,
      );
      return c.json(simpleError("Failed to publish draft"), 500);
    }
  });
}

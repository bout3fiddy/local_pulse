/**
 * Draft lifecycle routes — retry only. Publish is owned by
 * `routes/drafts/publish.ts` (WP-10) and mounted by the parent
 * `registerDraftRoutes` helper.
 *
 * Retry aliases to publish — the CLI / UI will POST to `/retry` after a
 * failed upload and expect the same published-event response shape on
 * success.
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
import { AuthErrorMessages } from "../../shared/error-messages";
import { simpleError, structuredError } from "../../shared/error-responses";
import type { DraftsRouteDeps } from "./crud";
import { buildPublishOptions } from "./publish";

export function registerDraftLifecycleRoutes(
  app: Hono<AppEnv>,
  deps: DraftsRouteDeps,
): void {
  app.post("/api/drafts/:draftId/retry", authRequired(), async (c) => {
    const user = c.get("user");
    if (!user) return c.json(simpleError(AuthErrorMessages.NOT_AUTHENTICATED), 401);

    const draftId = c.req.param("draftId");
    if (!isUuid(draftId)) {
      return c.json(
        structuredError(
          "draft_not_found",
          { draft_id: draftId },
          `Draft "${draftId}" is not a valid UUID — that string can't refer to a draft. Run \`localpulse drafts list --json\` to see available draft IDs.`,
        ),
        404,
      );
    }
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
        `[drafts] retry: unhandled error for draft ${draftId}:`,
        err,
      );
      return c.json(
        simpleError(
          `Publish retry failed unexpectedly for draft ${draftId} (see server logs). Retry safe in 30s; if the same draft keeps failing, run \`localpulse drafts lint <event.json>\` to recheck the payload.`,
        ),
        500,
      );
    }
  });
}

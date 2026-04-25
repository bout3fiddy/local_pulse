/**
 * `DELETE /api/poster/{id}` — remove a published poster + related rows
 * and attempt best-effort object-storage cleanup.
 *
 * Behavior:
 *   - 404 when the poster row is missing.
 *   - 403 on ownership mismatch.
 *   - 409 when the poster is not yet published.
 *   - Cleanup is best-effort; the response reports `cleanup_status` +
 *     `cleanup_errors` in all cases.
 */

import type { Hono } from "hono";

import type { AppEnv } from "../../app/createApp";
import { getPool } from "../../db/pool";
import {
  deletePosterAndChildren,
  fetchPosterMediaPaths,
} from "../../db/queries/edit";
import { authRequired } from "../../middleware/auth";
import {
  fetchPosterMetadata,
  isPublishableStatus,
  ownsByEmail,
} from "../../services/edit/ownership";
import {
  cleanupPosterStorage,
  computeCleanupStatus,
  defaultPosterStorage,
  type PosterStorage,
} from "../../services/edit/poster-storage";
import { AuthErrorMessages } from "../../shared/error-messages";
import { simpleError } from "../../shared/error-responses";

export interface RegisterDeleteOptions {
  /** Inject a custom storage adapter (tests / local-mode). */
  readonly storage?: PosterStorage;
}

export function registerDeleteRoute(
  app: Hono<AppEnv>,
  opts: RegisterDeleteOptions = {},
): void {
  const storage = opts.storage ?? defaultPosterStorage();

  app.delete("/api/poster/:posterId", authRequired(), async (c) => {
    const user = c.get("user");
    if (!user) return c.json(simpleError(AuthErrorMessages.NOT_AUTHENTICATED), 401);
    const posterId = c.req.param("posterId");

    try {
      const sql = getPool();
      const poster = await fetchPosterMetadata(sql, posterId);
      if (!poster) {
        return c.json(
          simpleError(
            `Poster ${posterId} not found — it may already be deleted, or never existed. Run \`localpulse search\` to find the correct poster_id.`,
          ),
          404,
        );
      }

      if (!ownsByEmail(poster.uploaded_by, user.email)) {
        return c.json(
          simpleError(
            `Poster ${posterId} is owned by another account — only the original publisher (or an admin) can delete it. Run \`localpulse auth status\` to confirm which account is logged in.`,
          ),
          403,
        );
      }

      // Delete must accept the same status set as PATCH: an `enriched`
      // row is publishable-but-pre-compile and should be deletable by
      // its owner. The prior narrow `PUBLISHED_POSTER_STATUSES` check
      // rejected `enriched` with a 409 even though PATCH accepted it.
      if (!isPublishableStatus(poster.status)) {
        return c.json(
          simpleError(
            `Poster ${posterId} is in state \`${poster.status ?? "unknown"}\` — only \`compiled\`/\`enriched\` posters can be deleted. Wait for the publish pipeline to finish, or check \`localpulse drafts list --json\` if this is still a draft.`,
          ),
          409,
        );
      }

      const filePath = poster.file_path;
      const cleanupErrors: string[] = [];

      // Capture media object paths BEFORE deleting DB rows so we can attempt
      // storage cleanup even if the row vanishes.
      let mediaRows: readonly {
        storage_path: string | null;
        preview_path: string | null;
      }[] = [];
      try {
        mediaRows = await fetchPosterMediaPaths(sql, posterId);
      } catch (err) {
        console.warn("Poster media lookup failed before delete", err);
        cleanupErrors.push("media_lookup_failed");
      }

      const deleted = await deletePosterAndChildren(sql, posterId);
      if (!deleted) {
        return c.json(
          simpleError(
            `Poster ${posterId} disappeared between ownership check and delete — likely a concurrent deletion. Treat as already deleted.`,
          ),
          404,
        );
      }

      const mediaObjectPaths: string[] = [];
      for (const row of mediaRows) {
        if (row.storage_path) mediaObjectPaths.push(row.storage_path);
        if (row.preview_path) mediaObjectPaths.push(row.preview_path);
      }
      const cleanupAttempted = Boolean(filePath) || mediaObjectPaths.length > 0;

      try {
        if (cleanupAttempted) {
          const errs = await cleanupPosterStorage({
            storage,
            filePath,
            mediaObjectPaths,
          });
          cleanupErrors.push(...errs);
        }
      } catch (err) {
        console.warn("Poster storage cleanup failed", err);
        cleanupErrors.push("storage_cleanup_failed");
      }

      return c.json({
        status: "success",
        poster_id: posterId,
        cleanup_status: computeCleanupStatus({
          attempted: cleanupAttempted,
          errors: cleanupErrors,
        }),
        cleanup_errors: cleanupErrors,
      });
    } catch (err) {
      console.error("Error deleting poster", err);
      return c.json(
        simpleError(
          `Could not delete poster ${posterId} (DB transaction failed). Retry safe in 30s; the poster was not deleted.`,
        ),
        500,
      );
    }
  });
}

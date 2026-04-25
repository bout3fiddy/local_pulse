/**
 * Draft media routes — list, upload, sync, delete.
 *
 * Upload flow is two-phase on purpose: R2 PUTs happen outside the DB
 * transaction (expensive, retryable), and the row insert runs under a
 * `SELECT ... FOR UPDATE` lock so concurrent uploaders can't exceed the
 * per-draft cap. On transaction failure we best-effort delete the
 * orphaned storage objects.
 */

import type { Context, Hono } from "hono";
import { randomUUID } from "node:crypto";
import type { Sql } from "postgres";
import { z } from "zod";

import { MediaListSyncSchema } from "@localpulse/api-contracts";

import type { AppEnv } from "../../app/createApp";
import { getSettings } from "../../config/env";
import { authRequired } from "../../middleware/auth";
import { validateBody } from "../../middleware/validate";
import { isTruthyFlag, parseMediaMultipart } from "../../shared/multipart";
import { isUuid } from "../../shared/uuid";
import { AuthErrorMessages } from "../../shared/error-messages";
import { simpleError, structuredError } from "../../shared/error-responses";

function draftNotFound(draftId: string): ReturnType<typeof structuredError> {
  return structuredError(
    "draft_not_found",
    { draft_id: draftId },
    `Draft ${draftId} not found — it may be deleted or owned by a different account. Run \`localpulse drafts list --json\` to see available drafts.`,
  );
}

function draftMediaNotFound(
  draftId: string,
  mediaId?: string,
): ReturnType<typeof structuredError> {
  return structuredError(
    "draft_media_not_found",
    mediaId ? { draft_id: draftId, media_id: mediaId } : { draft_id: draftId },
    mediaId
      ? `Draft ${draftId} media ${mediaId} not found — already deleted, or the id was never minted on this draft.`
      : `Draft ${draftId} has no media matching that id — already deleted, or the id was never minted on this draft.`,
  );
}
import {
  applyDraftMediaSync,
  checkDraftOwnership,
  clearDraftPrimaryMedia,
  deleteDraftMediaRow,
  listDraftMedia,
  listDraftMediaIdsForSync,
} from "../../db/queries/draft-media";
import { derivativeKeysForStoragePath } from "../../services/drafts/media-preview";
import { serializeDraftMediaRow } from "../../services/drafts/serializer";
import {
  MEDIA_TYPES,
  type MediaType,
} from "../../services/drafts/media-limits";
import { buildMediaArtifacts } from "../../services/drafts/media-upload/artifacts";
import { mapUploadError } from "../../services/drafts/media-upload/errors";
import { insertMediaRowTx } from "../../services/drafts/media-upload/insert";
import { preflightUpload } from "../../services/drafts/media-upload/preflight";
import {
  cleanupOrphans,
  uploadMediaArtifacts,
} from "../../services/drafts/media-upload/upload";
import { validateMediaBytes } from "../../services/drafts/media-upload/validate";
import type { DraftsRouteDeps } from "./crud";

interface ParsedUpload {
  readonly ok: true;
  readonly file: File;
  readonly mediaType: MediaType;
  readonly sortOrder: number;
  readonly isPrimary: boolean;
}

interface UploadParseError {
  readonly ok: false;
  readonly status: 400 | 415;
  readonly detail: string;
}

async function parseUploadForm(
  c: Context<AppEnv>,
): Promise<ParsedUpload | UploadParseError> {
  const result = await parseMediaMultipart(c, {
    fileFields: ["file", "upload"],
  });
  if (!result.ok) return result;

  const mediaType = String(result.fields.media_type ?? "");
  if (!MEDIA_TYPES.has(mediaType as MediaType)) {
    return {
      ok: false,
      status: 400,
      detail: `\`media_type\` "${mediaType}" not allowed — must be one of: ${[...MEDIA_TYPES].join(", ")}.`,
    };
  }
  const rawSort = Number(result.fields.sort_order ?? 0);
  if (!Number.isFinite(rawSort) || rawSort < 0) {
    return {
      ok: false,
      status: 400,
      detail: `\`sort_order\` must be a non-negative integer (got "${result.fields.sort_order ?? ""}"). Use 0 for the primary slot, 1+ for secondary slots.`,
    };
  }

  return {
    ok: true,
    file: result.file,
    mediaType: mediaType as MediaType,
    sortOrder: Math.trunc(rawSort),
    isPrimary: isTruthyFlag(result.fields.is_primary),
  };
}

export function registerDraftMediaRoutes(
  app: Hono<AppEnv>,
  deps: DraftsRouteDeps,
): void {
  // -------------------------------------------------------------------- list
  app.get("/api/drafts/:draftId/media", authRequired(), async (c) => {
    const user = c.get("user");
    if (!user) return c.json(simpleError(AuthErrorMessages.NOT_AUTHENTICATED), 401);

    const draftId = c.req.param("draftId");
    if (!isUuid(draftId)) return c.json(draftNotFound(draftId), 404);
    const settings = getSettings();
    const rows = await listDraftMedia(
      deps.sql,
      draftId,
      user.email,
      settings.media.maxPosterMediaFiles,
    );
    if (rows.length === 0) {
      const owns = await checkDraftOwnership(deps.sql, draftId, user.email);
      if (!owns) return c.json(draftNotFound(draftId), 404);
    }
    const payload = await Promise.all(
      rows.map((row) =>
        serializeDraftMediaRow(
          { storage: deps.storage, bucket: deps.draftsBucket },
          row,
        ),
      ),
    );
    return c.json(payload);
  });

  // ------------------------------------------------------------------ upload
  app.post("/api/drafts/:draftId/media", authRequired(), async (c) => {
    const user = c.get("user");
    if (!user) return c.json(simpleError(AuthErrorMessages.NOT_AUTHENTICATED), 401);
    const draftId = c.req.param("draftId");
    if (!isUuid(draftId)) return c.json(draftNotFound(draftId), 404);

    const parsed = await parseUploadForm(c);
    if (!parsed.ok) return c.json(simpleError(parsed.detail), parsed.status);

    const settings = getSettings();

    // Stages 1-4: pre-flight + byte validation + artifact encoding.
    // Each stage throws a typed error that `mapUploadError` translates
    // to a 4xx response; unknown errors bubble up to the 500 catch-all.
    let artifacts: Awaited<ReturnType<typeof buildMediaArtifacts>>;
    try {
      const preflight = await preflightUpload({
        sql: deps.sql,
        draftId,
        userEmail: user.email,
        mediaType: parsed.mediaType,
        maxTotal: settings.media.maxPosterMediaFiles,
        maxVideo: settings.media.maxPosterVideoFiles,
      });
      if (!preflight.owns) return c.json(draftNotFound(draftId), 404);

      const bytes = new Uint8Array(await parsed.file.arrayBuffer());
      const validated = await validateMediaBytes({
        file: parsed.file,
        bytes,
        mediaType: parsed.mediaType,
        maxVideoUploadBytes: settings.media.maxVideoUploadBytes,
      });
      artifacts = await buildMediaArtifacts({
        bytes: validated.bytes,
        ext: validated.ext,
        mediaType: parsed.mediaType,
        file: parsed.file,
        settings: settings.media,
      });
    } catch (err) {
      const mapped = mapUploadError(err);
      if (mapped) return c.json(mapped.body, mapped.status);
      throw err;
    }

    // Stage 5: storage upload. Primary PUT is a hard error (500);
    // preview / derivatives are best-effort (warn + continue).
    const objectKey = randomUUID().replace(/-/g, "");
    let uploaded: Awaited<ReturnType<typeof uploadMediaArtifacts>>;
    try {
      uploaded = await uploadMediaArtifacts({
        storage: deps.storage,
        bucket: deps.draftsBucket,
        internalUserId: user.internalUserId,
        objectKey,
        artifacts,
      });
    } catch (err) {
      console.error("[drafts] Failed to upload draft media:", err);
      return c.json(
        simpleError(
          `Storage write failed for draft ${draftId} primary media (R2 PUT failed). Retry safe in 30s; if persistent, run \`localpulse drafts delete ${draftId}\` and start over.`,
        ),
        500,
      );
    }

    // Stage 6: tx insert with locked ownership + cap re-check.
    try {
      const inserted = await insertMediaRowTx({
        sql: deps.sql,
        draftId,
        userEmail: user.email,
        mediaType: parsed.mediaType,
        sortOrder: parsed.sortOrder,
        isPrimary: parsed.isPrimary,
        maxTotal: settings.media.maxPosterMediaFiles,
        maxVideo: settings.media.maxPosterVideoFiles,
        uploaded,
      });
      const payload = await serializeDraftMediaRow(
        { storage: deps.storage, bucket: deps.draftsBucket },
        inserted,
      );
      return c.json(payload);
    } catch (err) {
      await cleanupOrphans(deps.storage, deps.draftsBucket, uploaded);
      const mapped = mapUploadError(err);
      if (mapped) return c.json(mapped.body, mapped.status);
      console.error("[drafts] Failed to insert draft media:", err);
      return c.json(
        simpleError(
          `Storage upload succeeded but DB insert failed for draft ${draftId} media — the orphaned object has been cleaned up. Retry safe in 30s.`,
        ),
        500,
      );
    }
  });

  // -------------------------------------------------------------------- sync
  app.put(
    "/api/drafts/:draftId/media",
    authRequired(),
    validateBody(MediaListSyncSchema),
    async (c) => {
      const user = c.get("user");
      if (!user) return c.json(simpleError(AuthErrorMessages.NOT_AUTHENTICATED), 401);
      const draftId = c.req.param("draftId");
      if (!isUuid(draftId)) return c.json(draftNotFound(draftId), 404);
      const body = c.get("validatedBody") as z.infer<typeof MediaListSyncSchema>;

      if (body.media.length === 0) {
        const owns = await checkDraftOwnership(deps.sql, draftId, user.email);
        if (!owns) return c.json(draftNotFound(draftId), 404);
        return c.json({ status: "success" });
      }

      const primaryCount = body.media.reduce(
        (n, m) => n + (m.is_primary ? 1 : 0),
        0,
      );
      if (primaryCount !== 1) {
        return c.json(
          simpleError(
            `Exactly one media item must have \`is_primary: true\` (got ${primaryCount}). Mark the poster slot as primary; secondaries get \`is_primary: false\`.`,
          ),
          400,
        );
      }

      try {
        await syncDraftMedia({
          sql: deps.sql,
          draftId,
          userEmail: user.email,
          items: body.media,
        });
        return c.json({ status: "success" });
      } catch (err) {
        if (err instanceof DraftMediaNotFoundError) {
          return c.json(
            structuredError(
              "draft_media_not_found",
              { draft_id: draftId, missing_media_id: err.mediaId },
              `Draft ${draftId} sync references media id ${err.mediaId} that does not belong to this draft — re-list with \`GET /api/drafts/${draftId}/media\` and retry with valid ids.`,
            ),
            404,
          );
        }
        console.error("[drafts] Failed to sync draft media:", err);
        return c.json(
          simpleError(
            "Could not sync draft media list (DB transaction failed mid-update). Retry safe in 30s; the media list was not modified.",
          ),
          500,
        );
      }
    },
  );

  // ------------------------------------------------------------------ delete
  app.delete(
    "/api/drafts/:draftId/media/:mediaId",
    authRequired(),
    async (c) => {
      const user = c.get("user");
      if (!user) return c.json(simpleError(AuthErrorMessages.NOT_AUTHENTICATED), 401);
      const draftId = c.req.param("draftId");
      const mediaId = c.req.param("mediaId");
      if (!isUuid(draftId) || !isUuid(mediaId)) {
        return c.json(draftMediaNotFound(draftId, mediaId), 404);
      }

      const row = await deleteDraftMediaRow(
        deps.sql,
        mediaId,
        draftId,
        user.email,
      );
      if (!row) return c.json(draftMediaNotFound(draftId, mediaId), 404);

      const deletions: string[] = [];
      if (row.storage_path) deletions.push(row.storage_path);
      if (row.preview_path) deletions.push(row.preview_path);
      // Images ship responsive WebP derivatives next to the original (see
      // the upload path above). Without this cleanup, each deletion
      // orphans up to three objects in the drafts bucket. Default null
      // `media_type` to "image" so this stays aligned with the publish
      // path (`iterMediaKeys`), which uses the same `?? "image"` default.
      if ((row.media_type ?? "image") === "image" && row.storage_path) {
        deletions.push(...derivativeKeysForStoragePath(row.storage_path));
      }
      await Promise.all(
        deletions.map((p) =>
          deps.storage.deleteObject(deps.draftsBucket, p).catch((err: unknown) => {
            console.warn(
              `[drafts] Failed to delete draft media ${p}:`,
              err,
            );
          }),
        ),
      );
      return c.json({ status: "success", media_id: String(mediaId) });
    },
  );
}

// ---------------------------------------------------------------------------
// Internal helpers
// ---------------------------------------------------------------------------

class DraftMediaNotFoundError extends Error {
  readonly mediaId: string;
  constructor(mediaId: string) {
    super(`Draft media ${mediaId} not found`);
    this.name = "DraftMediaNotFoundError";
    this.mediaId = mediaId;
  }
}

interface SyncArgs {
  readonly sql: Sql;
  readonly draftId: string;
  readonly userEmail: string;
  readonly items: z.infer<typeof MediaListSyncSchema>["media"];
}

async function syncDraftMedia(args: SyncArgs): Promise<void> {
  const settings = getSettings();
  await args.sql.begin(async (tx) => {
    const existing = await listDraftMediaIdsForSync(
      tx,
      args.draftId,
      args.userEmail,
      settings.media.maxPosterMediaFiles,
    );
    const existingIds = new Set(existing);
    for (const item of args.items) {
      if (!existingIds.has(String(item.id))) {
        throw new DraftMediaNotFoundError(String(item.id));
      }
    }
    await clearDraftPrimaryMedia(tx, args.draftId);
    for (const item of args.items) {
      await applyDraftMediaSync(tx, {
        mediaId: String(item.id),
        draftId: args.draftId,
        sortOrder: item.sort_order,
        isPrimary: item.is_primary,
      });
    }
  });
}

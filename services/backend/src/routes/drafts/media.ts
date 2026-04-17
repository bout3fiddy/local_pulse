/**
 * Draft media routes — list, upload, sync, delete.
 *
 * Port of the matching endpoints in
 * `src/local_pulse/public_runtime/api/draft_routes.py`:
 *   - `GET    /api/drafts/{draftId}/media`
 *   - `POST   /api/drafts/{draftId}/media`       (multipart upload)
 *   - `PUT    /api/drafts/{draftId}/media`       (sync primary/ordering)
 *   - `DELETE /api/drafts/{draftId}/media/{mediaId}`
 *
 * Upload contract (mirrors Python):
 *   1. Validate media type + sort order.
 *   2. Confirm draft ownership.
 *   3. Cheap pre-flight media-count/byte cap check.
 *   4. Validate bytes (image: magic byte; video: ftyp/EBML + size).
 *   5. Upload original to the drafts bucket via `AsyncStorageClient.putObject`.
 *   6. Best-effort preview (WebP for images via sharp).
 *   7. `SELECT ... FOR UPDATE` + re-check caps + optional `is_primary`
 *      reset + INSERT media row. On failure: delete orphaned R2 objects.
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
import { isUuid } from "../../shared/uuid";
import {
  ImageValidationError,
  validateImageUpload,
} from "../../shared/image-validator";
import {
  VideoValidationError,
  validateVideoUpload,
} from "../../shared/video-validator";
import { simpleError } from "../../shared/error-responses";
import {
  applyDraftMediaSync,
  checkDraftOwnership,
  clearDraftPrimaryMedia,
  deleteDraftMediaRow,
  fetchDraftMediaCounts,
  insertDraftMedia,
  listDraftMedia,
  listDraftMediaIdsForSync,
  lockDraftOwnerForUpdate,
} from "../../db/queries/draft-media";
import {
  checkDraftMediaLimits,
  DraftMediaLimitError,
} from "../../services/drafts/media-limits";
import {
  buildDraftImagePreview,
  buildDraftVideoPreview,
} from "../../services/drafts/media-preview";
import {
  transcodeVideo,
  VideoTranscodeError,
} from "../../shared/video-transcoder";
import { serializeDraftMediaRow } from "../../services/drafts/serializer";
import type { DraftsRouteDeps } from "./crud";

const MEDIA_TYPES = new Set(["image", "video"]);

interface ParsedUpload {
  readonly ok: true;
  readonly file: File;
  readonly mediaType: "image" | "video";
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
  const contentType = c.req.header("content-type") ?? "";
  if (!contentType.toLowerCase().includes("multipart/form-data")) {
    return { ok: false, status: 415, detail: "Expected multipart/form-data" };
  }
  let form: Record<string, unknown>;
  try {
    form = (await c.req.parseBody({ all: false })) as Record<string, unknown>;
  } catch (err) {
    return {
      ok: false,
      status: 400,
      detail: `Failed to read multipart body: ${(err as Error).message}`,
    };
  }
  const candidate = form.file ?? null;
  if (!(candidate instanceof File)) {
    return { ok: false, status: 400, detail: "Missing file in upload" };
  }
  const mediaType = String(form.media_type ?? "");
  if (!MEDIA_TYPES.has(mediaType)) {
    return { ok: false, status: 400, detail: "Invalid media type" };
  }
  const rawSort = Number(form.sort_order ?? 0);
  if (!Number.isFinite(rawSort) || rawSort < 0) {
    return { ok: false, status: 400, detail: "Sort order must be >= 0" };
  }
  const rawPrimary = form.is_primary;
  const isPrimary =
    rawPrimary === true ||
    rawPrimary === "true" ||
    rawPrimary === "1" ||
    rawPrimary === 1;
  return {
    ok: true,
    file: candidate,
    mediaType: mediaType as "image" | "video",
    sortOrder: Math.trunc(rawSort),
    isPrimary,
  };
}

async function readFileBytes(file: File): Promise<Uint8Array> {
  return new Uint8Array(await file.arrayBuffer());
}

export function registerDraftMediaRoutes(
  app: Hono<AppEnv>,
  deps: DraftsRouteDeps,
): void {
  // -------------------------------------------------------------------- list
  app.get("/api/drafts/:draftId/media", authRequired(), async (c) => {
    const user = c.get("user");
    if (!user) return c.json(simpleError("Not authenticated"), 401);

    const draftId = c.req.param("draftId");
    if (!isUuid(draftId)) return c.json(simpleError("Draft not found"), 404);
    const settings = getSettings();
    const rows = await listDraftMedia(
      deps.sql,
      draftId,
      user.email,
      settings.media.maxPosterMediaFiles,
    );
    if (rows.length === 0) {
      const owns = await checkDraftOwnership(deps.sql, draftId, user.email);
      if (!owns) return c.json(simpleError("Draft not found"), 404);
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
    if (!user) return c.json(simpleError("Not authenticated"), 401);
    const draftId = c.req.param("draftId");
    if (!isUuid(draftId)) return c.json(simpleError("Draft not found"), 404);

    const parsed = await parseUploadForm(c);
    if (!parsed.ok) {
      return c.json(simpleError(parsed.detail), parsed.status);
    }

    // Pre-flight ownership + cap check. Python also does an in-transaction
    // re-check before INSERT so concurrent uploaders can't race past the
    // cap — we do the same below.
    const owns = await checkDraftOwnership(deps.sql, draftId, user.email);
    if (!owns) return c.json(simpleError("Draft not found"), 404);

    const settings = getSettings();
    const preCounts = await fetchDraftMediaCounts(deps.sql, draftId);
    try {
      checkDraftMediaLimits({
        totalCount: preCounts.total,
        videoCount: preCounts.videos,
        mediaType: parsed.mediaType,
        maxTotal: settings.media.maxPosterMediaFiles,
        maxVideo: settings.media.maxPosterVideoFiles,
      });
    } catch (err) {
      if (err instanceof DraftMediaLimitError) {
        return c.json(simpleError(err.message), 413);
      }
      throw err;
    }

    // Validate bytes.
    const bytes = await readFileBytes(parsed.file);
    let ext: string;
    try {
      if (parsed.mediaType === "video") {
        const result = validateVideoUpload({
          filename: parsed.file.name,
          contentType: parsed.file.type || null,
          content: bytes,
          maxBytes: settings.media.maxVideoUploadBytes,
        });
        ext = result.ext;
      } else {
        const result = await validateImageUpload(parsed.file.name, bytes);
        ext = result.ext;
      }
    } catch (err) {
      if (err instanceof ImageValidationError || err instanceof VideoValidationError) {
        return c.json(simpleError(err.message), 400);
      }
      throw err;
    }

    // Transcode video before upload. Originals are never stored — we
    // normalize to H.264/AAC within the configured caps. Image uploads
    // go through as-is (the `sharp` preview is the size optimization).
    let uploadBytes: Uint8Array = bytes;
    let uploadExt = ext;
    let uploadContentType = parsed.file.type || "application/octet-stream";
    if (parsed.mediaType === "video") {
      try {
        const transcoded = await transcodeVideo(bytes, {
          ffmpegPath: settings.media.ffmpegPath,
          maxWidth: settings.media.videoTranscodeMaxWidth,
          maxHeight: settings.media.videoTranscodeMaxHeight,
          crf: settings.media.videoTranscodeCrf,
          preset: settings.media.videoTranscodePreset,
          audioBitrate: settings.media.videoTranscodeAudioBitrate,
          maxOutputBytes: settings.media.maxVideoUploadBytes,
          inputContentType: parsed.file.type || null,
        });
        if (!transcoded.skipped) {
          uploadBytes = new Uint8Array(
            transcoded.output.buffer,
            transcoded.output.byteOffset,
            transcoded.output.byteLength,
          );
          uploadExt = ".mp4";
          uploadContentType = "video/mp4";
        }
      } catch (err) {
        if (err instanceof VideoTranscodeError) {
          return c.json(simpleError(err.message), 400);
        }
        throw err;
      }
    }

    // Upload (transcoded) original.
    const objectKey = randomUUID().replace(/-/g, "");
    const objectPath = `${user.internalUserId}/${objectKey}${uploadExt}`;
    try {
      await deps.storage.putObject(
        deps.draftsBucket,
        objectPath,
        uploadBytes,
        uploadContentType,
      );
    } catch (err) {
      console.error("[drafts] Failed to upload draft media:", err);
      return c.json(simpleError("Failed to upload draft media"), 500);
    }

    // Best-effort preview. Images → WebP via sharp ladder. Videos →
    // ffmpeg poster-frame → same WebP ladder.
    let previewPath: string | null = null;
    let preview = null as Awaited<ReturnType<typeof buildDraftImagePreview>>;
    if (parsed.mediaType === "image") {
      preview = await buildDraftImagePreview(bytes);
    } else if (parsed.mediaType === "video") {
      // Use original bytes — the transcoded copy is already faststart mp4
      // but the original is what the uploader saw, so the poster frame
      // matches their expectation.
      preview = await buildDraftVideoPreview(
        bytes,
        settings.media.videoPosterFrameOffsetSeconds,
      );
    }
    if (preview) {
      const candidate = `${user.internalUserId}/${objectKey}_preview${preview.suffix}`;
      try {
        await deps.storage.putObject(
          deps.draftsBucket,
          candidate,
          preview.content,
          preview.contentType,
        );
        previewPath = candidate;
      } catch (err) {
        console.warn("[drafts] Failed to upload draft media preview:", err);
      }
    }

    // Insert media row under a FOR-UPDATE lock so concurrent uploaders
    // can't exceed the cap.
    const cleanupOrphans = async (): Promise<void> => {
      const paths = [objectPath, ...(previewPath ? [previewPath] : [])];
      await Promise.all(
        paths.map((p) =>
          deps.storage.deleteObject(deps.draftsBucket, p).catch((err: unknown) => {
            console.error(
              `[drafts] Failed to delete orphaned draft media ${p}:`,
              err,
            );
          }),
        ),
      );
    };

    try {
      const inserted = await deps.sql.begin(async (tx) => {
        const owns = await lockDraftOwnerForUpdate(tx, draftId, user.email);
        if (!owns) throw new DraftNotFoundInTxError();

        const counts = await fetchDraftMediaCounts(tx, draftId);
        checkDraftMediaLimits({
          totalCount: counts.total,
          videoCount: counts.videos,
          mediaType: parsed.mediaType,
          maxTotal: settings.media.maxPosterMediaFiles,
          maxVideo: settings.media.maxPosterVideoFiles,
        });

        if (parsed.isPrimary) {
          await clearDraftPrimaryMedia(tx, draftId);
        }
        const row = await insertDraftMedia(tx, {
          draftId,
          mediaType: parsed.mediaType,
          storagePath: objectPath,
          previewPath,
          sortOrder: parsed.sortOrder,
          isPrimary: parsed.isPrimary,
        });
        if (!row) throw new Error("insertDraftMedia returned no row");
        return row;
      });

      const payload = await serializeDraftMediaRow(
        { storage: deps.storage, bucket: deps.draftsBucket },
        inserted,
      );
      return c.json(payload);
    } catch (err) {
      await cleanupOrphans();
      if (err instanceof DraftNotFoundInTxError) {
        return c.json(simpleError("Draft not found"), 404);
      }
      if (err instanceof DraftMediaLimitError) {
        return c.json(simpleError(err.message), 413);
      }
      console.error("[drafts] Failed to insert draft media:", err);
      return c.json(simpleError("Failed to upload draft media"), 500);
    }
  });

  // -------------------------------------------------------------------- sync
  app.put(
    "/api/drafts/:draftId/media",
    authRequired(),
    validateBody(MediaListSyncSchema),
    async (c) => {
      const user = c.get("user");
      if (!user) return c.json(simpleError("Not authenticated"), 401);
      const draftId = c.req.param("draftId");
      if (!isUuid(draftId)) return c.json(simpleError("Draft not found"), 404);
      const body = c.get("validatedBody") as z.infer<typeof MediaListSyncSchema>;

      if (body.media.length === 0) {
        const owns = await checkDraftOwnership(deps.sql, draftId, user.email);
        if (!owns) return c.json(simpleError("Draft not found"), 404);
        return c.json({ status: "success" });
      }

      const primaryCount = body.media.reduce(
        (n, m) => n + (m.is_primary ? 1 : 0),
        0,
      );
      if (primaryCount !== 1) {
        return c.json(
          simpleError("One primary media item is required"),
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
          return c.json(simpleError("Draft media not found"), 404);
        }
        console.error("[drafts] Failed to sync draft media:", err);
        return c.json(simpleError("Failed to sync media"), 500);
      }
    },
  );

  // ------------------------------------------------------------------ delete
  app.delete(
    "/api/drafts/:draftId/media/:mediaId",
    authRequired(),
    async (c) => {
      const user = c.get("user");
      if (!user) return c.json(simpleError("Not authenticated"), 401);
      const draftId = c.req.param("draftId");
      const mediaId = c.req.param("mediaId");
      if (!isUuid(draftId) || !isUuid(mediaId)) {
        return c.json(simpleError("Draft media not found"), 404);
      }

      const row = await deleteDraftMediaRow(
        deps.sql,
        mediaId,
        draftId,
        user.email,
      );
      if (!row) return c.json(simpleError("Draft media not found"), 404);

      const deletions: string[] = [];
      if (row.storage_path) deletions.push(row.storage_path);
      if (row.preview_path) deletions.push(row.preview_path);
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

class DraftNotFoundInTxError extends Error {
  constructor() {
    super("Draft not found");
    this.name = "DraftNotFoundInTxError";
  }
}
class DraftMediaNotFoundError extends Error {
  constructor() {
    super("Draft media not found");
    this.name = "DraftMediaNotFoundError";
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
        throw new DraftMediaNotFoundError();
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

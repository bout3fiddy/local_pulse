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

import {
  canonicalContentType,
  MediaListSyncSchema,
} from "@localpulse/api-contracts";

import type { AppEnv } from "../../app/createApp";
import { getSettings } from "../../config/env";
import { authRequired } from "../../middleware/auth";
import { validateBody } from "../../middleware/validate";
import { isTruthyFlag, parseMediaMultipart } from "../../shared/multipart";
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
  buildDraftImageDerivatives,
  buildDraftImagePreview,
  buildDraftVideoPreview,
  derivativeKeyFor,
  derivativeKeysForStoragePath,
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
  // Accepting both `file` and `upload` keeps the draft and edit
  // multipart shapes identical — see WP-02 Exact Patch Checklist.
  const result = await parseMediaMultipart(c, {
    fileFields: ["file", "upload"],
  });
  if (!result.ok) return result;

  const mediaType = String(result.fields.media_type ?? "");
  if (!MEDIA_TYPES.has(mediaType)) {
    return { ok: false, status: 400, detail: "Invalid media type" };
  }
  const rawSort = Number(result.fields.sort_order ?? 0);
  if (!Number.isFinite(rawSort) || rawSort < 0) {
    return { ok: false, status: 400, detail: "Sort order must be >= 0" };
  }

  return {
    ok: true,
    file: result.file,
    mediaType: mediaType as "image" | "video",
    sortOrder: Math.trunc(rawSort),
    isPrimary: isTruthyFlag(result.fields.is_primary),
  };
}

async function readFileBytes(file: File): Promise<Uint8Array> {
  return new Uint8Array(await file.arrayBuffer());
}

/**
 * Return `canonicalContentType(ext)` unless `ext` is unknown to the
 * map, in which case fall back to a safe default. The image / video
 * validators already reject unknown extensions before we get here;
 * this guard exists only so an unexpected `transcodeVideo` ext can't
 * crash the upload path.
 */
function safeCanonicalContentType(ext: string): string {
  try {
    return canonicalContentType(ext);
  } catch {
    return "application/octet-stream";
  }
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

    // Pre-flight ownership + cap check. The in-transaction re-check
    // before INSERT (below) is what actually prevents concurrent
    // uploaders from racing past the cap.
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

    // Transcode (videos only) and preview-encode in parallel — each
    // spawns a separate ffmpeg process for video uploads, so they can
    // run independently on a multi-core host. Image uploads have no
    // transcode stage; only the sharp preview fires.
    const transcodePromise: Promise<
      | { bytes: Uint8Array; ext: string; contentType: string }
      | null
    > =
      parsed.mediaType === "video"
        ? transcodeVideo(bytes, {
            ffmpegPath: settings.media.ffmpegPath,
            maxWidth: settings.media.videoTranscodeMaxWidth,
            maxHeight: settings.media.videoTranscodeMaxHeight,
            crf: settings.media.videoTranscodeCrf,
            preset: settings.media.videoTranscodePreset,
            audioBitrate: settings.media.videoTranscodeAudioBitrate,
            maxOutputBytes: settings.media.maxVideoUploadBytes,
            inputContentType: parsed.file.type || null,
          }).then((r) =>
            r.skipped
              ? null
              : {
                  bytes: new Uint8Array(
                    r.output.buffer,
                    r.output.byteOffset,
                    r.output.byteLength,
                  ),
                  ext: ".mp4",
                  contentType: "video/mp4",
                },
          )
        : Promise.resolve(null);

    // Preview uses the original bytes so the poster frame matches what
    // the uploader saw, not the transcoded copy.
    const previewPromise =
      parsed.mediaType === "image"
        ? buildDraftImagePreview(bytes)
        : parsed.mediaType === "video"
          ? buildDraftVideoPreview(
              bytes,
              settings.media.videoPosterFrameOffsetSeconds,
            )
          : Promise.resolve(null);

    // Responsive srcset WebPs. Best-effort — see buildDraftImageDerivatives.
    const derivativesPromise =
      parsed.mediaType === "image"
        ? buildDraftImageDerivatives(bytes)
        : Promise.resolve([] as const);

    let transcoded: Awaited<typeof transcodePromise>;
    let preview: Awaited<typeof previewPromise>;
    let derivatives: Awaited<typeof derivativesPromise>;
    try {
      [transcoded, preview, derivatives] = await Promise.all([
        transcodePromise,
        previewPromise,
        derivativesPromise,
      ]);
    } catch (err) {
      if (err instanceof VideoTranscodeError) {
        return c.json(simpleError(err.message), 400);
      }
      throw err;
    }

    const uploadBytes = transcoded?.bytes ?? bytes;
    const uploadExt = transcoded?.ext ?? ext;
    // Derive the stored Content-Type from the validated extension so we
    // never trust the client-supplied multipart header. Fall back only
    // when the canonical map has no entry (unknown ext — caller's
    // validator would already have rejected), in which case we preserve
    // the legacy octet-stream behavior.
    const uploadContentType =
      transcoded?.contentType ?? safeCanonicalContentType(uploadExt);

    const objectKey = randomUUID().replace(/-/g, "");
    const objectPath = `${user.internalUserId}/${objectKey}${uploadExt}`;
    const previewPath: string | null = preview
      ? `${user.internalUserId}/${objectKey}_preview${preview.suffix}`
      : null;

    // Upload original + preview in parallel. Preview upload failures are
    // logged and swallowed — the media row still inserts without a
    // preview_path.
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
    let previewStored: string | null = null;
    if (preview && previewPath) {
      try {
        await deps.storage.putObject(
          deps.draftsBucket,
          previewPath,
          preview.content,
          preview.contentType,
        );
        previewStored = previewPath;
      } catch (err) {
        console.warn("[drafts] Failed to upload draft media preview:", err);
      }
    }

    // Upload each derivative independently. Failures only warn — the row
    // still inserts, and the frontend falls back to the original src.
    const derivativesStored: string[] = [];
    if (derivatives.length > 0) {
      const results = await Promise.allSettled(
        derivatives.map((d) => {
          const key = derivativeKeyFor(user.internalUserId, objectKey, d.width);
          return deps.storage
            .putObject(deps.draftsBucket, key, d.content, d.contentType)
            .then(() => key);
        }),
      );
      for (const r of results) {
        if (r.status === "fulfilled") {
          derivativesStored.push(r.value);
        } else {
          console.warn(
            "[drafts] Failed to upload draft media derivative:",
            r.reason,
          );
        }
      }
    }

    const cleanupOrphans = async (): Promise<void> => {
      const paths = [
        objectPath,
        ...(previewStored ? [previewStored] : []),
        ...derivativesStored,
      ];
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
          previewPath: previewStored,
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

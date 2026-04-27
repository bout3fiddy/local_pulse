/**
 * Poster media CRUD endpoints.
 *
 * Ports:
 *   - POST   /api/poster/{id}/media             — upload new media
 *   - POST   /api/poster/{id}/media/{mid}/replace — swap an existing item
 *   - PUT    /api/poster/{id}/media             — sync ordering / primary
 *   - DELETE /api/poster/{id}/media/{mid}       — remove one item
 *
 * Upload + replace use the injected `PosterStorage` adapter; if no
 * concrete client is registered the adapter throws with a descriptive
 * error so the wiring failure surfaces immediately.
 */

import type { Context, Hono } from "hono";
import { z } from "zod";

import { canonicalContentType, MediaListSyncSchema } from "@localpulse/api-contracts";

import type { AppEnv } from "../../app/createApp";
import { getPool } from "../../db/pool";
import {
  advisoryLock,
  applyMediaSyncUpdate,
  clearPrimaryMedia,
  deleteMediaRow,
  fetchPosterMediaCounts,
  insertPosterMedia,
  lockPosterMediaForSync,
  lockAndFetchMediaForReplace,
  updateMediaRow,
  type PosterMediaRowOut,
} from "../../db/queries/edit";
import { authRequired } from "../../middleware/auth";
import { validateBody } from "../../middleware/validate";
import { buildPosterUrl } from "../../services/events/poster-url";
import {
  defaultPosterStorage,
  type PosterStorage,
} from "../../services/edit/poster-storage";
import { getSettings } from "../../config/env";
import { AuthErrorMessages } from "../../shared/error-messages";
import { codedError, simpleError } from "../../shared/error-responses";
import {
  ImageValidationError,
  validateImageUpload,
} from "../../shared/image-validator";
import { isTruthyFlag, parseMediaMultipart } from "../../shared/multipart";
import {
  validateVideoUpload,
  VideoValidationError,
} from "../../shared/video-validator";
import { requirePosterOwner } from "./ownership";

/**
 * Authoritative Content-Type + byte-level validation for poster media.
 * `File.type` is client-controlled (multipart header), so trusting it
 * would allow storing HTML/JS under image/ paths and serving stored
 * XSS from the app origin via `/api/posters/*`. Always run magic-byte
 * validation and derive the stored contentType from the validated
 * extension instead of the multipart header.
 */
async function validateUploadBytes(
  parsed: ParsedMultipart,
  bytes: Uint8Array,
  maxVideoBytes: number,
): Promise<
  | { ok: true; contentType: string }
  | { ok: false; status: 400 | 415 | 413; detail: string }
> {
  try {
    if (parsed.mediaType === "video") {
      const result = validateVideoUpload({
        filename: parsed.file.name,
        contentType: parsed.file.type || null,
        content: bytes,
        maxBytes: maxVideoBytes,
      });
      return { ok: true, contentType: canonicalContentType(result.ext) };
    }
    const result = await validateImageUpload(parsed.file.name, bytes);
    return { ok: true, contentType: canonicalContentType(result.ext) };
  } catch (err) {
    if (err instanceof ImageValidationError || err instanceof VideoValidationError) {
      const message = err.message;
      if (message.toLowerCase().includes("too large")) {
        return { ok: false, status: 413, detail: message };
      }
      if (message.toLowerCase().includes("not a valid")) {
        return { ok: false, status: 415, detail: message };
      }
      return { ok: false, status: 400, detail: message };
    }
    throw err;
  }
}

const ALLOWED_MEDIA_TYPES = new Set(["image", "video"]);

export interface RegisterMediaRoutesOptions {
  readonly storage?: PosterStorage;
}

function serializeMediaRow(row: PosterMediaRowOut): Record<string, unknown> {
  return {
    id: String(row.id),
    poster_id: String(row.poster_id),
    media_type: row.media_type,
    sort_order: row.sort_order,
    is_primary: Boolean(row.is_primary),
    width: row.width,
    height: row.height,
    duration_seconds: row.duration_seconds,
    media_url: row.storage_path ? buildPosterUrl(row.storage_path) : null,
    preview_url: row.preview_path ? buildPosterUrl(row.preview_path) : null,
  };
}

interface ParsedMultipart {
  readonly ok: true;
  readonly file: File;
  readonly mediaType: string;
  readonly sortOrder: number;
  readonly isPrimary: boolean;
}

interface MultipartError {
  readonly ok: false;
  readonly status: 400 | 415;
  readonly detail: string;
}

async function parseMultipart(
  c: Context<AppEnv>,
): Promise<ParsedMultipart | MultipartError> {
  const result = await parseMediaMultipart(c, {
    fileFields: ["file", "upload"],
  });
  if (!result.ok) return result;

  const mediaType = String(result.fields.media_type ?? "");
  if (!ALLOWED_MEDIA_TYPES.has(mediaType)) {
    return { ok: false, status: 400, detail: "Invalid media type" };
  }
  const rawSort = Number(result.fields.sort_order ?? 0);
  if (!Number.isFinite(rawSort) || rawSort < 0) {
    return { ok: false, status: 400, detail: "Sort order must be >= 0" };
  }

  return {
    ok: true,
    file: result.file,
    mediaType,
    sortOrder: Math.trunc(rawSort),
    isPrimary: isTruthyFlag(result.fields.is_primary),
  };
}

export function registerMediaRoutes(
  app: Hono<AppEnv>,
  opts: RegisterMediaRoutesOptions = {},
): void {
  const storage = opts.storage ?? defaultPosterStorage();

  // ---------------------------------------------------------------- upload
  app.post("/api/poster/:posterId/media", authRequired(), async (c) => {
    const user = c.get("user");
    if (!user) return c.json(codedError(AuthErrorMessages.NOT_AUTHENTICATED, "auth_token_invalid"), 401);
    const posterId = c.req.param("posterId");

    const owned = await requirePosterOwner(c, posterId, user.email);
    if (!owned.ok) return owned.response;

    const parsed = await parseMultipart(c);
    if (!parsed.ok) return c.json(simpleError(parsed.detail), parsed.status as 400);

    const settings = getSettings();
    const bytes = new Uint8Array(await parsed.file.arrayBuffer());
    const validated = await validateUploadBytes(
      parsed,
      bytes,
      settings.media.maxVideoUploadBytes,
    );
    if (!validated.ok) {
      return c.json(simpleError(validated.detail), validated.status as 400);
    }

    let stored;
    try {
      stored = await storage.uploadObject({
        posterId,
        mediaType: parsed.mediaType as "image" | "video",
        filename: parsed.file.name,
        // Use server-derived contentType, NOT the client-supplied one.
        contentType: validated.contentType,
        bytes,
      });
    } catch (err) {
      console.error("Failed to upload poster media", err);
      return c.json(
        simpleError(
          `Storage write failed for poster ${posterId} new media (R2 PUT failed). Retry safe in 30s.`,
        ),
        500,
      );
    }

    const sql = getPool();
    try {
      let row: PosterMediaRowOut | null = null;
      await sql.begin(async (tx) => {
        await advisoryLock(tx, posterId);
        const counts = await fetchPosterMediaCounts(tx, posterId);
        if (counts.total + 1 > settings.media.maxPosterMediaFiles) {
          throw new MediaLimitError("Poster media limit reached");
        }
        if (
          parsed.mediaType === "video" &&
          counts.videos + 1 > settings.media.maxPosterVideoFiles
        ) {
          throw new MediaLimitError("Poster video limit reached");
        }
        if (parsed.isPrimary) await clearPrimaryMedia(tx, posterId);
        row = await insertPosterMedia(tx, {
          posterId,
          mediaType: parsed.mediaType,
          storagePath: stored.objectPath,
          sortOrder: parsed.sortOrder,
          isPrimary: parsed.isPrimary,
        });
      });
      if (!row) throw new Error("insertPosterMedia returned no row");
      return c.json(serializeMediaRow(row));
    } catch (err) {
      await storage.deleteObject(stored.objectPath).catch(() => {});
      if (err instanceof MediaLimitError) {
        return c.json(simpleError(err.message), 400);
      }
      console.error("Failed to persist poster media", err);
      return c.json(
        simpleError(
          `Storage upload succeeded but DB insert failed for poster ${posterId} media — orphaned object cleaned up. Retry safe in 30s.`,
        ),
        500,
      );
    }
  });

  // ---------------------------------------------------------------- replace
  app.post(
    "/api/poster/:posterId/media/:mediaId/replace",
    authRequired(),
    async (c) => {
      const user = c.get("user");
      if (!user) return c.json(codedError(AuthErrorMessages.NOT_AUTHENTICATED, "auth_token_invalid"), 401);
      const posterId = c.req.param("posterId");
      const mediaId = c.req.param("mediaId");

      const owned = await requirePosterOwner(c, posterId, user.email);
      if (!owned.ok) return owned.response;

      const parsed = await parseMultipart(c);
      if (!parsed.ok) {
        return c.json(simpleError(parsed.detail), parsed.status as 400);
      }

      const settings = getSettings();
      const bytes = new Uint8Array(await parsed.file.arrayBuffer());
      const validated = await validateUploadBytes(
        parsed,
        bytes,
        settings.media.maxVideoUploadBytes,
      );
      if (!validated.ok) {
        return c.json(simpleError(validated.detail), validated.status as 400);
      }

      let stored;
      try {
        stored = await storage.uploadObject({
          posterId,
          mediaType: parsed.mediaType as "image" | "video",
          filename: parsed.file.name,
          // Use server-derived contentType, NOT the client-supplied one.
          contentType: validated.contentType,
          bytes,
        });
      } catch (err) {
        console.error("Failed to upload replacement media", err);
        return c.json(
          simpleError(
            `Storage write failed for poster ${posterId} replacement media (R2 PUT failed). Retry safe in 30s.`,
          ),
          500,
        );
      }

      const sql = getPool();
      const oldPaths: string[] = [];
      try {
        let row: PosterMediaRowOut | null = null;
        await sql.begin(async (tx) => {
          await advisoryLock(tx, posterId);
          const existing = await lockAndFetchMediaForReplace(tx, mediaId, posterId);
          if (!existing) throw new MediaNotFoundError("Media item not found");
          if (parsed.mediaType === "video" && existing.media_type !== "video") {
            const counts = await fetchPosterMediaCounts(tx, posterId);
            if (counts.videos + 1 > settings.media.maxPosterVideoFiles) {
              throw new MediaLimitError("Poster video limit reached");
            }
          }
          if (parsed.isPrimary) await clearPrimaryMedia(tx, posterId);
          row = await updateMediaRow(tx, {
            mediaId,
            posterId,
            mediaType: parsed.mediaType,
            storagePath: stored.objectPath,
            sortOrder: parsed.sortOrder,
            isPrimary: parsed.isPrimary,
          });
          if (!row) throw new Error("updateMediaRow returned no row");
          for (const p of [existing.storage_path, existing.preview_path]) {
            if (p && p !== stored.objectPath) oldPaths.push(p);
          }
        });
        // Fire-and-forget old-object cleanup. Failures are logged only.
        for (const p of oldPaths) {
          storage.deleteObject(p).catch((err) => {
            console.warn("Failed to delete replaced media object", p, err);
          });
        }
        if (!row) throw new Error("updateMediaRow post-commit row missing");
        return c.json(serializeMediaRow(row));
      } catch (err) {
        await storage.deleteObject(stored.objectPath).catch(() => {});
        if (err instanceof MediaLimitError) return c.json(simpleError(err.message), 400);
        if (err instanceof MediaNotFoundError) return c.json(simpleError(err.message), 404);
        console.error("Failed to replace media", err);
        return c.json(
          simpleError(
            `Could not replace media ${mediaId} on poster ${posterId} (DB transaction failed; uploaded object cleaned up). Retry safe in 30s.`,
          ),
          500,
        );
      }
    },
  );

  // ---------------------------------------------------------------- sync
  app.put(
    "/api/poster/:posterId/media",
    authRequired(),
    validateBody(MediaListSyncSchema),
    async (c) => {
      const user = c.get("user");
      if (!user) return c.json(codedError(AuthErrorMessages.NOT_AUTHENTICATED, "auth_token_invalid"), 401);
      const posterId = c.req.param("posterId");

      const owned = await requirePosterOwner(c, posterId, user.email);
      if (!owned.ok) return owned.response;

      const body = c.get("validatedBody") as z.infer<typeof MediaListSyncSchema>;
      if (!body.media || body.media.length === 0) {
        return c.json({ status: "success" });
      }

      const primaryCount = body.media.reduce(
        (n, m) => n + (m.is_primary ? 1 : 0),
        0,
      );
      if (primaryCount !== 1) {
        return c.json(
          simpleError("Exactly one primary media item required"),
          400,
        );
      }

      try {
        const sql = getPool();
        await sql.begin(async (tx) => {
          await advisoryLock(tx, posterId);
          const existing = await lockPosterMediaForSync(tx, posterId);
          const existingIds = new Set(existing.map((r) => String(r.id)));
          const requestedIds = new Set(body.media.map((m) => String(m.id)));

          for (const id of requestedIds) {
            if (!existingIds.has(id)) {
              throw new MediaNotFoundError("Media item not found");
            }
          }
          if (existingIds.size !== requestedIds.size) {
            throw new SyncMismatchError(
              "Sync payload must include every media item for the poster",
            );
          }

          await clearPrimaryMedia(tx, posterId);
          for (const item of body.media) {
            await applyMediaSyncUpdate(tx, {
              mediaId: String(item.id),
              posterId,
              sortOrder: item.sort_order,
              isPrimary: item.is_primary,
            });
          }
        });
        return c.json({ status: "success" });
      } catch (err) {
        if (err instanceof MediaNotFoundError) return c.json(simpleError(err.message), 404);
        if (err instanceof SyncMismatchError) return c.json(simpleError(err.message), 400);
        console.error("Failed to sync media", err);
        return c.json(
          simpleError(
            `Could not sync media list for poster ${posterId} (DB transaction failed mid-update). Retry safe in 30s; the media list was not modified.`,
          ),
          500,
        );
      }
    },
  );

  // ---------------------------------------------------------------- delete
  app.delete(
    "/api/poster/:posterId/media/:mediaId",
    authRequired(),
    async (c) => {
      const user = c.get("user");
      if (!user) return c.json(codedError(AuthErrorMessages.NOT_AUTHENTICATED, "auth_token_invalid"), 401);
      const posterId = c.req.param("posterId");
      const mediaId = c.req.param("mediaId");

      const owned = await requirePosterOwner(c, posterId, user.email);
      if (!owned.ok) return owned.response;

      try {
        const sql = getPool();
        const row = await deleteMediaRow(sql, mediaId, posterId);
        if (!row) {
          return c.json(
            codedError(
              `Media ${mediaId} on poster ${posterId} not found — already deleted, or the id was never minted on this poster.`,
              "media_not_found",
            ),
            404,
          );
        }

        for (const p of [row.storage_path, row.preview_path]) {
          if (!p) continue;
          storage.deleteObject(p).catch((err) => {
            console.warn("Failed to delete media object", p, err);
          });
        }
        return c.json({ status: "success" });
      } catch (err) {
        console.error("Failed to delete media", err);
        return c.json(
          simpleError(
            `Could not delete media ${mediaId} from poster ${posterId} (DB write failed). Retry safe in 30s; the row was not removed.`,
          ),
          500,
        );
      }
    },
  );
}

// ---------------------------------------------------------------------------
// Internal errors used to shape the response without unwinding manually.
// ---------------------------------------------------------------------------

class MediaLimitError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "MediaLimitError";
  }
}
class MediaNotFoundError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "MediaNotFoundError";
  }
}
class SyncMismatchError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "SyncMismatchError";
  }
}

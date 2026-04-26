/**
 * R2 poster proxy: `GET /api/posters/{path}`.
 *
 * Streams bytes from the published **posters** bucket (not drafts).
 * Supports `Range:` byte-range requests so browsers can seek into video
 * posters. Draft-bucket key patterns are rejected with 404.
 */

import type { Hono } from "hono";

import type { AppEnv } from "../app/createApp";
import { getSettings } from "../config/env";
import { STATIC_CACHE_CONTROL } from "../config/constants";
import { codedError, simpleError } from "../shared/error-responses";
import { normalizeStorageKey, StorageKeyError } from "../shared/path-utils";
import {
  createRangedR2SyncClient,
  RANGE_NOT_SATISFIABLE,
  type RangedSyncStorageClient,
} from "../storage/r2-sync";

/** Path prefixes that look like draft bucket keys — refuse via 404. */
const DRAFT_KEY_PREFIXES = ["drafts/", "draft/"];

/**
 * Allowlisted poster content types. Objects are user-uploaded media, so
 * the stored `Content-Type` is attacker-influenced — anything that could
 * be executed by a browser under the app origin (e.g. `text/html`,
 * `application/javascript`, `image/svg+xml`) must not be streamed back
 * with its original type. We coerce those to `application/octet-stream`
 * and force attachment disposition so browsers never render the bytes.
 */
const SAFE_POSTER_MIME_PREFIXES = ["image/", "video/", "audio/"] as const;
const SAFE_POSTER_MIME_DENYLIST = new Set([
  "image/svg+xml",
  "image/svg",
  "image/svg-xml",
]);

function sanitizePosterContentType(
  raw: string,
): { contentType: string; safe: boolean } {
  const lowered = raw.split(";")[0].trim().toLowerCase();
  if (SAFE_POSTER_MIME_DENYLIST.has(lowered)) {
    return { contentType: "application/octet-stream", safe: false };
  }
  if (SAFE_POSTER_MIME_PREFIXES.some((p) => lowered.startsWith(p))) {
    return { contentType: raw, safe: true };
  }
  return { contentType: "application/octet-stream", safe: false };
}

export interface PosterRouteOptions {
  /** Bucket that holds published posters. Defaults to
   *  `settings.r2.bucketName` or "posters" when unset. */
  bucket?: string;
  /** Storage client injection seam for tests. */
  client?: RangedSyncStorageClient;
}

function resolveBucket(override: string | undefined): string {
  if (override) return override;
  return getSettings().r2.bucketName ?? "posters";
}

function isDraftKey(key: string): boolean {
  const lowered = key.toLowerCase();
  return DRAFT_KEY_PREFIXES.some((p) => lowered.startsWith(p));
}

function streamToBuffer(body: ReadableStream<Uint8Array>): ReadableStream<Uint8Array> {
  // The body coming back from the S3 SDK is already a ReadableStream when
  // running under Bun/undici. Return it unchanged so the runtime can pipe
  // it straight to the response socket.
  return body;
}

function buildHeaders(opts: {
  contentType: string;
  contentLength: number | null;
  etag: string | null;
  lastModified: Date | null;
  contentRange?: string;
  acceptRanges?: boolean;
  forceAttachment?: boolean;
}): Headers {
  const headers = new Headers();
  headers.set("Content-Type", opts.contentType);
  if (opts.contentLength !== null) {
    headers.set("Content-Length", String(opts.contentLength));
  }
  if (opts.etag) headers.set("ETag", opts.etag);
  if (opts.lastModified) {
    headers.set("Last-Modified", opts.lastModified.toUTCString());
  }
  headers.set("Cache-Control", STATIC_CACHE_CONTROL);
  if (opts.acceptRanges !== false) headers.set("Accept-Ranges", "bytes");
  if (opts.contentRange) headers.set("Content-Range", opts.contentRange);
  // Defense-in-depth against stored media that carries an executable
  // MIME type: prevent the browser from rendering it inline.
  if (opts.forceAttachment) {
    headers.set("Content-Disposition", "attachment");
    headers.set("X-Content-Type-Options", "nosniff");
  }
  return headers;
}

export function registerPosterRoutes(
  app: Hono<AppEnv>,
  options: PosterRouteOptions = {},
): void {
  const bucket = resolveBucket(options.bucket);
  // Lazy-build the client so tests that don't hit this route don't boot
  // the SDK.
  let cachedClient: RangedSyncStorageClient | null = options.client ?? null;
  function getClient(): RangedSyncStorageClient {
    if (cachedClient === null) cachedClient = createRangedR2SyncClient(bucket);
    return cachedClient;
  }

  app.get("/api/posters/*", async (c) => {
    const url = new URL(c.req.url);
    // `/api/posters/` is an 11-char prefix.
    const rawPath = url.pathname.slice("/api/posters/".length);
    if (!rawPath) return c.json(simpleError("Invalid poster path"), 400);

    let safeKey: string;
    try {
      safeKey = normalizeStorageKey(rawPath);
    } catch (err) {
      if (err instanceof StorageKeyError) {
        return c.json(
          simpleError(
            "Poster object path is malformed (rejected by storage-key validator). Use the path from `/api/cli/events/:id/editable` or the canonical event detail endpoint.",
          ),
          400,
        );
      }
      throw err;
    }

    if (isDraftKey(safeKey)) {
      // Matching a drafts-bucket pattern — refuse silently so enumeration
      // is uninformative.
      return c.json(codedError(
        "Poster object not found at the requested path — the poster may have been deleted, moved, or the URL is stale.",
        "poster_not_found",
      ), 404);
    }

    const client = getClient();
    const rangeHeader = c.req.header("range");
    const payload = rangeHeader
      ? await client.getObjectRange(safeKey, rangeHeader)
      : await client.getObject(safeKey);
    if (payload === RANGE_NOT_SATISFIABLE) {
      // Client asked for bytes past EOF (or malformed Range). Respond
      // with a valid 416 instead of bubbling into a 500.
      return new Response(null, {
        status: 416,
        headers: { "Accept-Ranges": "bytes" },
      });
    }
    if (!payload) return c.json(codedError(
        "Poster object not found at the requested path — the poster may have been deleted, moved, or the URL is stale.",
        "poster_not_found",
      ), 404);

    // Only emit 206 when the upstream actually returned a partial range
    // (indicated by a Content-Range header). If R2 ignored the Range
    // request and streamed the full object, fall back to 200 — a 206
    // without Content-Range is invalid per RFC 7233 and breaks media
    // seeking clients.
    const servedRange = Boolean(rangeHeader && payload.contentRange);
    // Sanitize attacker-controlled Content-Type: posters are user
    // uploads, so streaming them back with their stored MIME type is a
    // stored-XSS vector. Allow only image/video/audio prefixes; anything
    // else (including text/html, application/*, image/svg+xml) is
    // coerced to application/octet-stream with Content-Disposition:
    // attachment so browsers can't execute the bytes.
    const sanitized = sanitizePosterContentType(payload.contentType);
    const headers = buildHeaders({
      contentType: sanitized.contentType,
      contentLength: payload.contentLength,
      etag: payload.etag,
      lastModified: payload.lastModified,
      contentRange: servedRange ? (payload.contentRange ?? undefined) : undefined,
      forceAttachment: !sanitized.safe,
    });
    const status = servedRange ? 206 : 200;
    return new Response(streamToBuffer(payload.body), { status, headers });
  });
}

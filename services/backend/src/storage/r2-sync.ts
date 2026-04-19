/**
 * R2-backed poster-serving client (sync/read surface).
 *
 * Narrowed to the operations the poster proxy needs:
 *   - `headObject` — metadata-only probe
 *   - `getObject`  — fetch body + metadata (optionally a byte range)
 *
 * Tests inject their own `SyncStorageClient` and never touch this module.
 */

import { GetObjectCommand, HeadObjectCommand } from "@aws-sdk/client-s3";

import {
  coerceLastModified,
  getR2Client,
  isInvalidRange,
  isNotFound,
} from "./r2-shared";
import type { ObjectMetadata, ObjectPayload, SyncStorageClient } from "./sync";

/**
 * Sentinel returned by `getObjectRange` when the upstream rejects the
 * Range header with `InvalidRange` (HTTP 416). The poster proxy
 * translates it to a structured 416 response.
 */
export const RANGE_NOT_SATISFIABLE = Symbol("RANGE_NOT_SATISFIABLE");
export type RangeNotSatisfiable = typeof RANGE_NOT_SATISFIABLE;

async function doHead(
  bucket: string,
  key: string,
): Promise<ObjectMetadata | null> {
  try {
    const resp = await getR2Client().send(
      new HeadObjectCommand({ Bucket: bucket, Key: key }),
    );
    return {
      key,
      contentType: resp.ContentType ?? "application/octet-stream",
      contentLength: resp.ContentLength ?? 0,
      etag: resp.ETag ?? null,
      lastModified: coerceLastModified(resp.LastModified),
    };
  } catch (err) {
    if (isNotFound(err)) return null;
    throw err;
  }
}

async function doGet(
  bucket: string,
  key: string,
  range?: string,
): Promise<ObjectPayload | null | RangeNotSatisfiable> {
  try {
    const resp = await getR2Client().send(
      new GetObjectCommand({ Bucket: bucket, Key: key, Range: range }),
    );
    const body = resp.Body as unknown as ReadableStream<Uint8Array> | undefined;
    if (!body) return null;
    return {
      key,
      contentType: resp.ContentType ?? "application/octet-stream",
      contentLength: resp.ContentLength ?? 0,
      etag: resp.ETag ?? null,
      lastModified: coerceLastModified(resp.LastModified),
      body,
      contentRange: resp.ContentRange ?? null,
    };
  } catch (err) {
    if (isNotFound(err)) return null;
    if (range && isInvalidRange(err)) return RANGE_NOT_SATISFIABLE;
    throw err;
  }
}

/**
 * Build a `SyncStorageClient` bound to a specific R2 bucket. The bucket is
 * baked in so callers can't accidentally reach into other buckets through
 * this surface.
 */
export function createR2SyncClient(bucket: string): SyncStorageClient {
  return {
    headObject: (key) => doHead(bucket, key),
    getObject: async (key) => {
      const out = await doGet(bucket, key);
      // A non-range read should never surface RANGE_NOT_SATISFIABLE; if
      // the upstream somehow produces one, treat it as absent.
      return out === RANGE_NOT_SATISFIABLE ? null : out;
    },
  };
}

/**
 * Extended variant of {@link SyncStorageClient} that accepts a Range
 * header. The poster proxy uses this to support byte-range requests.
 * Returns `RANGE_NOT_SATISFIABLE` when the upstream rejects the range
 * with HTTP 416 so callers can emit a structured response instead of
 * bubbling a 500.
 */
export interface RangedSyncStorageClient extends SyncStorageClient {
  getObjectRange(
    key: string,
    range: string,
  ): Promise<ObjectPayload | null | RangeNotSatisfiable>;
}

export function createRangedR2SyncClient(bucket: string): RangedSyncStorageClient {
  return {
    headObject: (key) => doHead(bucket, key),
    getObject: async (key) => {
      const out = await doGet(bucket, key);
      return out === RANGE_NOT_SATISFIABLE ? null : out;
    },
    getObjectRange: (key, range) => doGet(bucket, key, range),
  };
}

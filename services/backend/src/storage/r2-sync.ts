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

import { coerceLastModified, getR2Client, isNotFound } from "./r2-shared";
import type { ObjectMetadata, ObjectPayload, SyncStorageClient } from "./sync";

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
): Promise<ObjectPayload | null> {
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
    getObject: (key) => doGet(bucket, key),
  };
}

/**
 * Extended variant of {@link SyncStorageClient} that accepts a Range
 * header. The poster proxy uses this to support byte-range requests.
 */
export interface RangedSyncStorageClient extends SyncStorageClient {
  getObjectRange(key: string, range: string): Promise<ObjectPayload | null>;
}

export function createRangedR2SyncClient(bucket: string): RangedSyncStorageClient {
  return {
    headObject: (key) => doHead(bucket, key),
    getObject: (key) => doGet(bucket, key),
    getObjectRange: (key, range) => doGet(bucket, key, range),
  };
}

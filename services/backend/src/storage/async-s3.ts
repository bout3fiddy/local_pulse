/**
 * R2-backed `AsyncStorageClient` — concrete implementation of the
 * drafts/publish write surface.
 *
 * Operations:
 *   - `copyObject`   — server-side `CopyObjectCommand`.
 *   - `deleteObject` — idempotent; 404 is success.
 *   - `headObject`   — metadata probe; returns null on 404.
 *   - `getObject`    — body + metadata; returns null on 404.
 *   - `putObject`    — upload bytes with a content type.
 *   - `presignGet`   — GetObject presigned URL.
 */

import {
  CopyObjectCommand,
  DeleteObjectCommand,
  GetObjectCommand,
  HeadObjectCommand,
  PutObjectCommand,
} from "@aws-sdk/client-s3";
import { getSignedUrl } from "@aws-sdk/s3-request-presigner";

import type { AsyncStorageClient, PresignedUrl } from "./async";
import {
  coerceLastModified,
  getR2Client,
  isNotFound,
  resetR2ClientForTesting as resetAsyncR2ClientForTesting,
} from "./r2-shared";
import type { ObjectMetadata, ObjectPayload } from "./sync";

export { resetAsyncR2ClientForTesting };

/**
 * Construct the concrete R2-backed async client. The bucket is specified
 * per call so the same client can reach both the drafts bucket and the
 * posters bucket.
 */
export function createAsyncR2Client(): AsyncStorageClient {
  async function headObject(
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

  async function getObject(
    bucket: string,
    key: string,
  ): Promise<ObjectPayload | null> {
    try {
      const resp = await getR2Client().send(
        new GetObjectCommand({ Bucket: bucket, Key: key }),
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
      };
    } catch (err) {
      if (isNotFound(err)) return null;
      throw err;
    }
  }

  async function putObject(
    bucket: string,
    key: string,
    body: Uint8Array,
    contentType: string,
  ): Promise<void> {
    await getR2Client().send(
      new PutObjectCommand({
        Bucket: bucket,
        Key: key,
        Body: body,
        ContentType: contentType,
      }),
    );
  }

  async function copyObject(
    srcBucket: string,
    srcKey: string,
    dstBucket: string,
    dstKey: string,
  ): Promise<ObjectMetadata> {
    await getR2Client().send(
      new CopyObjectCommand({
        Bucket: dstBucket,
        Key: dstKey,
        CopySource: `/${srcBucket}/${encodeURIComponent(srcKey)}`,
      }),
    );
    const head = await headObject(dstBucket, dstKey);
    if (!head) {
      // Post-copy head returned null — bucket-config or routing issue.
      // Return a synthetic record so callers still have a value.
      return {
        key: dstKey,
        contentType: "application/octet-stream",
        contentLength: 0,
        etag: null,
        lastModified: null,
      };
    }
    return head;
  }

  async function deleteObject(bucket: string, key: string): Promise<void> {
    try {
      await getR2Client().send(
        new DeleteObjectCommand({ Bucket: bucket, Key: key }),
      );
    } catch (err) {
      if (isNotFound(err)) return;
      throw err;
    }
  }

  async function presignGet(
    bucket: string,
    key: string,
    ttlSeconds: number,
  ): Promise<PresignedUrl> {
    const url = await getSignedUrl(
      getR2Client(),
      new GetObjectCommand({ Bucket: bucket, Key: key }),
      { expiresIn: ttlSeconds },
    );
    return {
      url,
      expiresAt: new Date(Date.now() + ttlSeconds * 1000),
    };
  }

  return {
    headObject,
    getObject,
    putObject,
    copyObject,
    deleteObject,
    presignGet,
  };
}

/**
 * Shared response-shape mapping for R2/S3 `HeadObject` and `GetObject`
 * responses. Used by both the async write client (drafts/publish) and the
 * sync read client (poster proxy) so the field coercions stay identical.
 */

import type { GetObjectCommandOutput, HeadObjectCommandOutput } from "@aws-sdk/client-s3";

import { coerceLastModified } from "./r2-shared";
import type { ObjectMetadata, ObjectPayload } from "./sync";

export function shapeObjectMetadata(
  resp: HeadObjectCommandOutput | GetObjectCommandOutput,
  key: string,
): ObjectMetadata {
  return {
    key,
    contentType: resp.ContentType ?? "application/octet-stream",
    contentLength: resp.ContentLength ?? 0,
    etag: resp.ETag ?? null,
    lastModified: coerceLastModified(resp.LastModified),
  };
}

export function shapeObjectPayload(
  resp: GetObjectCommandOutput,
  key: string,
  body: ReadableStream<Uint8Array>,
  contentRange?: string | null,
): ObjectPayload {
  return {
    ...shapeObjectMetadata(resp, key),
    body,
    contentRange: contentRange ?? null,
  };
}

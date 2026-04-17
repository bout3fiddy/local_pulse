/**
 * Interface stub for drafts / publish R2 access (WP-08/10 fill).
 *
 * This is the read/write surface used by the draft + publish flow. The
 * concrete implementation will wrap R2's S3-compatible API.
 */

import type { ObjectMetadata, ObjectPayload } from "./sync";

export interface PresignedUrl {
  readonly url: string;
  readonly expiresAt: Date;
}

export interface AsyncStorageClient {
  /** Fetch object metadata without transferring the body. Returns null for 404. */
  headObject(bucket: string, key: string): Promise<ObjectMetadata | null>;

  /** Fetch an object (body + metadata). Returns null for 404. */
  getObject(bucket: string, key: string): Promise<ObjectPayload | null>;

  /**
   * Upload raw bytes into a bucket at the given key. Overwrites any
   * existing object at that key. Content-Type defaults to
   * `application/octet-stream` when callers have no better hint.
   */
  putObject(
    bucket: string,
    key: string,
    body: Uint8Array,
    contentType: string,
  ): Promise<void>;

  /** Copy an object between buckets; returns destination metadata. */
  copyObject(
    srcBucket: string,
    srcKey: string,
    dstBucket: string,
    dstKey: string,
  ): Promise<ObjectMetadata>;

  /** Delete an object; no-op on 404. */
  deleteObject(bucket: string, key: string): Promise<void>;

  /** Build a presigned GET URL with TTL seconds. */
  presignGet(
    bucket: string,
    key: string,
    ttlSeconds: number,
  ): Promise<PresignedUrl>;
}

/**
 * Read-only R2 surface used by the poster / static-asset routes. Concrete
 * implementations are backed by R2's S3-compatible HTTP API.
 */

export interface ObjectMetadata {
  readonly key: string;
  readonly contentType: string;
  readonly contentLength: number;
  readonly etag: string | null;
  readonly lastModified: Date | null;
}

export interface ObjectPayload extends ObjectMetadata {
  readonly body: ReadableStream<Uint8Array>;
  /**
   * When the upstream returned a byte-range slice, the raw
   * `Content-Range: bytes start-end/total` value. Null for full-object
   * responses. Required to emit a valid 206 response.
   */
  readonly contentRange?: string | null;
}

export interface SyncStorageClient {
  /** Fetch object metadata without transferring the body. Returns null for 404. */
  headObject(key: string): Promise<ObjectMetadata | null>;

  /** Fetch an object (body + metadata). Returns null for 404. */
  getObject(key: string): Promise<ObjectPayload | null>;
}

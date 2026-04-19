/**
 * Interface stub for poster-serving R2 access (WP-07 fills).
 *
 * This is the read-only surface used by the poster / static-asset routes.
 * WP-07 will provide the concrete implementation backed by the R2
 * S3-compatible HTTP API. Exporting the interface here keeps later WPs from
 * re-inventing shapes.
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

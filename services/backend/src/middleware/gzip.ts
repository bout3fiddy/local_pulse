/**
 * GZip middleware. Thin wrapper over Hono's built-in compressor with a 1024
 * byte floor, matching FastAPI's `GZipMiddleware(minimum_size=1024)`.
 */

import { compress } from "hono/compress";
import type { MiddlewareHandler } from "hono";

const GZIP_MINIMUM_SIZE_BYTES = 1024;

export function gzipMiddleware(): MiddlewareHandler {
  // Do not force `encoding: 'gzip'`. Leaving it undefined lets Hono respect
  // Accept-Encoding so clients that don't opt in receive uncompressed bodies.
  // FastAPI's GZipMiddleware behaves the same way.
  return compress({
    threshold: GZIP_MINIMUM_SIZE_BYTES,
  });
}

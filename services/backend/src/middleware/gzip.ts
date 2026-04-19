/**
 * GZip middleware. Thin wrapper over Hono's built-in compressor with a 1024
 * byte minimum-size floor.
 */

import { compress } from "hono/compress";
import type { MiddlewareHandler } from "hono";

const GZIP_MINIMUM_SIZE_BYTES = 1024;

export function gzipMiddleware(): MiddlewareHandler {
  // Do not force `encoding: 'gzip'`. Leaving it undefined lets Hono respect
  // Accept-Encoding so clients that don't opt in receive uncompressed bodies.
  return compress({
    threshold: GZIP_MINIMUM_SIZE_BYTES,
  });
}

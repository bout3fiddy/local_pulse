/**
 * Content hash for the `posters.text_hash` column.
 *
 * Port of `publish_service.py:150-160`: SHA-256 over primary media bytes
 * when available; when the storage backend cannot serve bytes (local dev
 * without R2, stubbed backend in tests) we fall back to SHA-256 over the
 * storage path so the poster row still gets a stable unique key.
 *
 * NOTE on naming: Python's variable is `content_hash` but the DB column
 * it lands in is `posters.text_hash` — the column name predates the
 * metadata-first pipeline and is kept for schema stability.
 */

import { createHash } from "node:crypto";

export function sha256Hex(buf: Uint8Array | string): string {
  const hash = createHash("sha256");
  if (typeof buf === "string") hash.update(buf, "utf8");
  else hash.update(buf);
  return hash.digest("hex");
}

/**
 * Compute the content hash. Prefers bytes; falls back to the storage
 * path string only when bytes are unavailable (`null`). Matches Python's
 * `if primary_image_bytes is not None: ... else: ...` semantics — even
 * an empty-bytes payload goes through `sha256(bytes)`, because the
 * storage backend differentiates "no bytes to serve" from "served zero
 * bytes".
 */
export function computeContentHash(args: {
  primaryBytes: Uint8Array | null;
  storagePath: string;
}): string {
  if (args.primaryBytes !== null) {
    return sha256Hex(args.primaryBytes);
  }
  return sha256Hex(args.storagePath);
}

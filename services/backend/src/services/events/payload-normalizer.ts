/**
 * Normalize event-related payloads once at the boundary.
 *
 * Port of
 * `src/local_pulse/public_runtime/serializers/event_payload_normalizer.py`.
 * Today this module covers pricing coalescing only. Additional canonical
 * rules go here as the search_blob shape evolves.
 */

import type { SearchBlob } from "./search-blob";

/** Return canonical pricing from a search blob: `pricing` wins, else `price`. */
export function normalizeSearchBlobPricing(blob: SearchBlob): unknown {
  return blob.pricing ?? blob.price;
}

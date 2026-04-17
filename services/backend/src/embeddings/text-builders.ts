/**
 * Embedding text builders. Port of the text-shaping rules used by
 * `src/local_pulse/shared/embedding_service.py:build_event_embedding_text`
 * and `build_event_identity_text`.
 *
 * The search path uses the raw query string as-is, but the read side of
 * this port exposes the same helpers so downstream callers (publish
 * pipeline reuse during WP-13 parity) share one source of truth.
 */

const CONTEXT_SCALAR_KEYS = [
  "title",
  "venue_name",
  "venue_city",
  "event_type",
  "date",
] as const;
const CONTEXT_LIST_KEYS = ["artists", "tags"] as const;
const FULL_TEXT_LIMIT = 500;

const IDENTITY_SCALAR_KEYS = ["event_type", "title"] as const;
const IDENTITY_LIST_KEYS = ["tags"] as const;

function buildText(
  blob: Record<string, unknown>,
  scalarKeys: readonly string[],
  listKeys: readonly string[],
  fullTextLimit: number,
): string {
  const parts: string[] = [];
  for (const key of scalarKeys) {
    const val = blob[key];
    if (typeof val === "string" && val.trim().length > 0) {
      parts.push(val.trim());
    }
  }
  for (const key of listKeys) {
    const val = blob[key];
    if (!Array.isArray(val)) continue;
    for (const s of val) {
      if (typeof s === "string" && s.trim().length > 0) parts.push(s.trim());
    }
  }
  if (fullTextLimit > 0) {
    const ft = blob.full_text;
    if (typeof ft === "string" && ft.length > 0) {
      parts.push(ft.slice(0, fullTextLimit));
    }
  }
  return parts.join(" | ");
}

export function buildEventEmbeddingText(blob: Record<string, unknown>): string {
  return buildText(blob, CONTEXT_SCALAR_KEYS, CONTEXT_LIST_KEYS, FULL_TEXT_LIMIT);
}

export function buildEventIdentityText(blob: Record<string, unknown>): string {
  return buildText(blob, IDENTITY_SCALAR_KEYS, IDENTITY_LIST_KEYS, 0);
}

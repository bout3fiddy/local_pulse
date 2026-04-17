/**
 * JSON-object coercion helpers for SEO routes.
 *
 * Port of `src/local_pulse/public_runtime/utils/json_object_coercion.py`.
 * Accepts either a parsed object or a raw JSON string; returns a plain
 * object when the payload parses to one, otherwise null.
 */

export function coerceJsonObject(value: unknown): Record<string, unknown> | null {
  if (value && typeof value === "object" && !Array.isArray(value)) {
    return value as Record<string, unknown>;
  }
  if (typeof value !== "string") return null;

  try {
    const parsed = JSON.parse(value) as unknown;
    if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
      return parsed as Record<string, unknown>;
    }
    return null;
  } catch {
    return null;
  }
}

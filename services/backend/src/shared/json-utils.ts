/**
 * Defensive JSONB parser for DB columns that may be strings or objects at
 * read time (postgres.js returns strings for untyped JSONB in some cases;
 * typed queries return parsed objects). Mirrors Python's `_safe_json` —
 * never throws, returns null on any parse failure.
 */

export function parseJsonField(value: unknown): unknown {
  if (value === null || value === undefined) return null;
  if (typeof value === "string") {
    if (value.length === 0) return null;
    try {
      return JSON.parse(value) as unknown;
    } catch {
      return null;
    }
  }
  return value;
}

export function parseJsonObject(value: unknown): Record<string, unknown> | null {
  const parsed = parseJsonField(value);
  if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
    return parsed as Record<string, unknown>;
  }
  return null;
}

export function parseJsonArray(value: unknown): unknown[] {
  const parsed = parseJsonField(value);
  return Array.isArray(parsed) ? (parsed as unknown[]) : [];
}

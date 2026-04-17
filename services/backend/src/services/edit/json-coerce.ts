/**
 * JSON object coercion. Port of
 * `public_runtime/utils/json_object_coercion.py`.
 *
 * Accepts either a plain object or a JSON-encoded string and returns the
 * object or `null`. Arrays and scalars become `null` — the helper is
 * intentionally strict about returning a `Record<string, unknown>`.
 */

export interface CoerceOptions {
  readonly fieldName: string;
  readonly recordId?: string | null;
  readonly logger?: (msg: string) => void;
}

export function coerceJsonObject(
  rawValue: unknown,
  opts: CoerceOptions,
): Record<string, unknown> | null {
  if (rawValue === null || rawValue === undefined) return null;
  if (typeof rawValue === "object" && !Array.isArray(rawValue)) {
    return rawValue as Record<string, unknown>;
  }
  if (typeof rawValue !== "string") return null;
  try {
    const parsed = JSON.parse(rawValue) as unknown;
    if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
      return parsed as Record<string, unknown>;
    }
    return null;
  } catch (err) {
    opts.logger?.(
      `Failed to parse ${opts.fieldName} for record_id=${opts.recordId ?? "?"}: ${(err as Error).message}`,
    );
    return null;
  }
}
